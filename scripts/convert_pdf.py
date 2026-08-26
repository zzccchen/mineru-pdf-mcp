from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import importlib.metadata
import json
import os
import shutil
import time
from datetime import timedelta
from pathlib import Path
from typing import Any

from conversion_artifacts import referenced_images_exist
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from page_mapping import markdown_has_page_markers
from runtime_selection import RuntimeSelection, resolve_runtime

MIME_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}

CACHE_SCHEMA_VERSION = 6
INTERNAL_STATE_DIR = ".pdf_mcp"
MANIFEST_NAME = "conversion_manifest.json"
DEBUG_ARTIFACTS_ENV = "PDF_MCP_KEEP_DEBUG_ARTIFACTS"
DEBUG_SUMMARY_FIELDS = (
    "mineru_artifacts",
    "mineru_stdout",
    "mineru_stderr",
    "text_quality_report",
    "native_text",
    "ocr_raw_markdown",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert a local PDF to Markdown with adaptive CPU/GPU inference."
    )
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument(
        "--preserve-charts",
        action="store_true",
        help="Keep chart regions as images instead of converting them to tables.",
    )
    parser.add_argument(
        "--skip-formula-repair",
        action="store_true",
        help="Skip the default PP-FormulaNet_plus-L second recognition stage.",
    )
    parser.add_argument(
        "--backend",
        choices=("auto", "mineru", "paddle"),
        default="auto",
        help="Use MinerU when installed, with PaddleOCR as the fallback.",
    )
    parser.add_argument(
        "--device",
        choices=("auto", "cpu", "gpu"),
        default=os.environ.get("PDF_MCP_DEVICE", "auto"),
        help="Choose CPU/GPU automatically unless explicitly overridden.",
    )
    return parser.parse_args()


async def convert_with_paddle(
    input_pdf: Path,
    output_dir: Path,
    preserve_charts: bool,
    device: str = "gpu:0",
) -> dict[str, object]:
    project_root = Path(__file__).resolve().parents[1]
    python_exe = project_root / ".venv" / "Scripts" / "python.exe"
    launcher = project_root / "scripts" / "run_mcp.py"

    env = os.environ.copy()
    env.update(
        {
            "PADDLEOCR_MCP_MODEL": "PaddleOCR-VL-1.6",
            "PADDLEOCR_MCP_PPOCR_SOURCE": "local",
            "PADDLEOCR_MCP_DEVICE": device,
            "PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK": "True",
        }
    )
    server = StdioServerParameters(
        command=str(python_exe),
        args=[str(launcher)],
        env=env,
        cwd=project_root,
    )

    async with stdio_client(server) as (read_stream, write_stream):
        async with ClientSession(
            read_stream,
            write_stream,
            read_timeout_seconds=timedelta(seconds=1800),
        ) as session:
            await session.initialize()
            result = await session.call_tool(
                "paddleocr_vl",
                {
                    "input_data": str(input_pdf),
                    "return_images": True,
                    "runtime_params": {
                        "use_chart_recognition": not preserve_charts,
                    },
                },
            )

    if result.isError:
        error_text = "\n".join(
            item.text
            for item in result.content
            if getattr(item, "type", None) == "text"
        )
        raise RuntimeError(error_text or "PaddleOCR MCP returned an error.")

    output_dir.mkdir(parents=True, exist_ok=True)
    images_dir = output_dir / "images"
    markdown_parts: list[str] = []
    image_count = 0

    for item in result.content:
        item_type = getattr(item, "type", None)
        if item_type == "text":
            markdown_parts.append(item.text)
        elif item_type == "image":
            image_count += 1
            images_dir.mkdir(parents=True, exist_ok=True)
            extension = MIME_EXTENSIONS.get(item.mimeType, ".bin")
            image_name = f"figure-{image_count:03d}{extension}"
            image_path = images_dir / image_name
            image_path.write_bytes(base64.b64decode(item.data))
            markdown_parts.append(f"\n![Extracted figure](images/{image_name})\n")

    markdown = "\n".join(markdown_parts).strip() + "\n"
    markdown_path = output_dir / f"{input_pdf.stem}.md"
    markdown_path.write_text(markdown, encoding="utf-8")

    return {
        "input": str(input_pdf),
        "markdown": str(markdown_path),
        "characters": len(markdown),
        "images": image_count,
        "preserve_charts": preserve_charts,
        "backend": "paddle",
        "runtime_device": "gpu" if device.startswith("gpu") else "cpu",
        "runtime_engine": "paddleocr-vl",
        "backend_version": importlib.metadata.version("paddleocr-mcp"),
    }


def resolve_backend(requested: str) -> str:
    """Backward-compatible backend-only view of the resolved runtime."""
    return resolve_runtime(requested).backend


def backend_version(backend: str) -> str:
    if backend == "mineru":
        from mineru_backend import mineru_runtime_version

        return mineru_runtime_version()
    return importlib.metadata.version("paddleocr-mcp")


def _source_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _cache_key(
    input_pdf: Path,
    backend: str,
    version: str,
    preserve_charts: bool,
    skip_formula_repair: bool,
    runtime_identity: str | None = None,
) -> dict[str, Any]:
    stat = input_pdf.stat()
    return {
        "schema": CACHE_SCHEMA_VERSION,
        "source_sha256": _source_sha256(input_pdf),
        "source_size": stat.st_size,
        "backend": backend,
        "runtime": runtime_identity or backend,
        "backend_version": version,
        "preserve_charts": preserve_charts,
        "skip_formula_repair": skip_formula_repair,
        "keep_debug_artifacts": _keep_debug_artifacts(),
    }


def _load_cached_summary(
    output_dir: Path, expected_key: dict[str, Any]
) -> dict[str, Any] | None:
    manifest_path = output_dir / INTERNAL_STATE_DIR / MANIFEST_NAME
    if not manifest_path.is_file():
        return None
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    if manifest.get("cache_key") != expected_key:
        return None
    summary = manifest.get("summary")
    if not isinstance(summary, dict):
        return None
    markdown = Path(str(summary.get("markdown", "")))
    if not markdown.is_file() or not referenced_images_exist(markdown):
        return None
    if summary.get("backend") == "mineru":
        if not markdown_has_page_markers(markdown, summary.get("page_count")):
            return None
    if summary.get("quality_status") == "review_required":
        review = Path(str(summary.get("review", "")))
        if not review.is_file():
            return None
    cached = dict(summary)
    cached["cache_hit"] = True
    cached["elapsed_seconds"] = 0.0
    return cached


def _keep_debug_artifacts() -> bool:
    value = os.environ.get(DEBUG_ARTIFACTS_ENV, "0").strip().lower()
    if value in {"", "0", "false", "no", "off"}:
        return False
    if value in {"1", "true", "yes", "on"}:
        return True
    raise ValueError(
        f"{DEBUG_ARTIFACTS_ENV} must be a boolean value such as 0 or 1."
    )


def _remove_output_artifact(output_dir: Path, artifact: Path) -> None:
    if not artifact.exists() and not artifact.is_symlink():
        return
    resolved_output = output_dir.resolve()
    resolved_artifact = artifact.resolve()
    try:
        resolved_artifact.relative_to(resolved_output)
    except ValueError as exc:
        raise ValueError(
            f"Refusing to remove artifact outside output: {artifact}"
        ) from exc
    if resolved_artifact == resolved_output:
        raise ValueError(
            f"Refusing to remove the output directory itself: {output_dir}"
        )
    if artifact.is_dir() and not artifact.is_symlink():
        shutil.rmtree(artifact)
    else:
        artifact.unlink()


def _cleanup_success_artifacts(
    input_pdf: Path,
    output_dir: Path,
    summary: dict[str, Any],
) -> None:
    """Remove diagnostics after success unless explicit debug retention is on."""
    for legacy_artifact in (
        output_dir / "page_map.json",
        output_dir / MANIFEST_NAME,
        output_dir / f"{MANIFEST_NAME}.tmp",
    ):
        _remove_output_artifact(output_dir, legacy_artifact)
    if _keep_debug_artifacts():
        return
    artifacts = (
        output_dir / "mineru_work",
        output_dir / "mineru.stdout.log",
        output_dir / "mineru.stderr.log",
        output_dir / f"{input_pdf.stem}.native.txt",
        output_dir / f"{input_pdf.stem}.ocr.raw.md",
        output_dir / "text_quality_report.json",
    )
    for artifact in artifacts:
        _remove_output_artifact(output_dir, artifact)
    for field in DEBUG_SUMMARY_FIELDS:
        summary.pop(field, None)


def _write_manifest(
    output_dir: Path, cache_key: dict[str, Any], summary: dict[str, Any]
) -> None:
    state_dir = output_dir / INTERNAL_STATE_DIR
    state_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = state_dir / MANIFEST_NAME
    temporary_path = state_dir / f"{MANIFEST_NAME}.tmp"
    temporary_path.write_text(
        json.dumps(
            {"cache_key": cache_key, "summary": summary},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    temporary_path.replace(manifest_path)


def prepare_conversion(
    input_pdf: Path,
    output_dir: Path,
    requested_backend: str,
    preserve_charts: bool,
    skip_formula_repair: bool,
    requested_device: str | None = None,
) -> tuple[RuntimeSelection, str, dict[str, Any], dict[str, Any] | None]:
    """Resolve the runtime and check its content-addressed result cache."""
    selection = resolve_runtime(requested_backend, requested_device)
    selected_version = backend_version(selection.backend)
    cache_key = _cache_key(
        input_pdf=input_pdf,
        backend=selection.backend,
        version=selected_version,
        preserve_charts=preserve_charts,
        skip_formula_repair=skip_formula_repair,
        runtime_identity=selection.cache_identity,
    )
    return (
        selection,
        selected_version,
        cache_key,
        _load_cached_summary(output_dir, cache_key),
    )


def main() -> None:
    args = parse_args()
    input_pdf = args.input.resolve()
    if not input_pdf.is_file():
        raise FileNotFoundError(f"Input PDF not found: {input_pdf}")
    if input_pdf.suffix.lower() != ".pdf":
        raise ValueError(f"Input is not a PDF: {input_pdf}")

    project_root = Path(__file__).resolve().parents[1]
    output_dir = (
        args.output_dir.resolve()
        if args.output_dir
        else project_root
        / "output"
        / "pdf"
        / (input_pdf.stem + ("_preserve_charts" if args.preserve_charts else ""))
    )
    selection, selected_version, cache_key, cached = prepare_conversion(
        input_pdf=input_pdf,
        output_dir=output_dir,
        requested_backend=args.backend,
        preserve_charts=args.preserve_charts,
        skip_formula_repair=args.skip_formula_repair,
        requested_device=args.device,
    )
    if cached is not None:
        print(json.dumps(cached, ensure_ascii=False, indent=2))
        return

    started = time.perf_counter()
    if selection.backend == "mineru":
        from mineru_backend import convert_with_mineru

        summary = convert_with_mineru(
            input_pdf=input_pdf,
            output_dir=output_dir,
            preserve_charts=args.preserve_charts,
            engine=selection.engine,
            device=selection.device,
        )
    else:
        summary = asyncio.run(
            convert_with_paddle(
                input_pdf,
                output_dir,
                args.preserve_charts,
                selection.paddle_device,
            )
        )
    from text_hybrid import hybridize_markdown_text

    summary.update(
        hybridize_markdown_text(
            input_pdf=input_pdf,
            markdown_path=Path(str(summary["markdown"])),
            output_dir=output_dir,
        )
    )
    if (
        selection.backend == "paddle"
        and selection.device == "gpu"
        and not args.skip_formula_repair
    ):
        from formula_repair import repair_markdown_formulas

        summary.update(
            repair_markdown_formulas(
                input_pdf=input_pdf,
                markdown_path=Path(str(summary["markdown"])),
                output_dir=output_dir,
                device=selection.paddle_device,
            )
        )
    else:
        (output_dir / "formula_repair_report.json").unlink(missing_ok=True)
        (output_dir / "formula_review.md").unlink(missing_ok=True)
    from quality_review import write_conversion_review

    summary.update(write_conversion_review(output_dir))
    summary["characters"] = len(
        Path(str(summary["markdown"])).read_text(encoding="utf-8")
    )
    summary["backend"] = selection.backend
    summary["backend_version"] = selected_version
    summary["runtime_device"] = selection.device
    summary["runtime_engine"] = selection.engine
    summary["cache_hit"] = False
    _cleanup_success_artifacts(input_pdf, output_dir, summary)
    summary["elapsed_seconds"] = round(time.perf_counter() - started, 3)
    _write_manifest(output_dir, cache_key, summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
