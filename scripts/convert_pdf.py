from __future__ import annotations

import argparse
import asyncio
import base64
from datetime import timedelta
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import time
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


MIME_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}

CACHE_SCHEMA_VERSION = 2


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert a local PDF to Markdown through PaddleOCR-VL MCP."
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
    return parser.parse_args()


async def convert_with_paddle(
    input_pdf: Path, output_dir: Path, preserve_charts: bool
) -> dict[str, object]:
    project_root = Path(__file__).resolve().parents[1]
    python_exe = project_root / ".venv" / "Scripts" / "python.exe"
    launcher = project_root / "scripts" / "run_mcp.py"

    env = os.environ.copy()
    env.update(
        {
            "PADDLEOCR_MCP_MODEL": "PaddleOCR-VL-1.6",
            "PADDLEOCR_MCP_PPOCR_SOURCE": "local",
            "PADDLEOCR_MCP_DEVICE": "gpu:0",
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
        "backend_version": importlib.metadata.version("paddleocr-mcp"),
    }


def resolve_backend(requested: str) -> str:
    from mineru_backend import mineru_is_available

    if requested == "auto":
        return "mineru" if mineru_is_available() else "paddle"
    if requested == "mineru" and not mineru_is_available():
        raise FileNotFoundError(
            "MinerU backend requested but .venv-mineru is unavailable. "
            "Run scripts/setup-mineru.ps1 first."
        )
    return requested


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
) -> dict[str, Any]:
    stat = input_pdf.stat()
    return {
        "schema": CACHE_SCHEMA_VERSION,
        "source_sha256": _source_sha256(input_pdf),
        "source_size": stat.st_size,
        "backend": backend,
        "backend_version": version,
        "preserve_charts": preserve_charts,
        "skip_formula_repair": skip_formula_repair,
    }


def _load_cached_summary(
    output_dir: Path, expected_key: dict[str, Any]
) -> dict[str, Any] | None:
    manifest_path = output_dir / "conversion_manifest.json"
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
    if not markdown.is_file():
        return None
    if summary.get("quality_status") == "review_required":
        review = Path(str(summary.get("review", "")))
        if not review.is_file():
            return None
    cached = dict(summary)
    cached["cache_hit"] = True
    cached["elapsed_seconds"] = 0.0
    return cached


def _write_manifest(
    output_dir: Path, cache_key: dict[str, Any], summary: dict[str, Any]
) -> None:
    manifest_path = output_dir / "conversion_manifest.json"
    temporary_path = output_dir / "conversion_manifest.json.tmp"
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
) -> tuple[str, str, dict[str, Any], dict[str, Any] | None]:
    """Resolve the runtime and check its content-addressed result cache."""
    selected_backend = resolve_backend(requested_backend)
    selected_version = backend_version(selected_backend)
    cache_key = _cache_key(
        input_pdf=input_pdf,
        backend=selected_backend,
        version=selected_version,
        preserve_charts=preserve_charts,
        skip_formula_repair=skip_formula_repair,
    )
    return (
        selected_backend,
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
    selected_backend, selected_version, cache_key, cached = prepare_conversion(
        input_pdf=input_pdf,
        output_dir=output_dir,
        requested_backend=args.backend,
        preserve_charts=args.preserve_charts,
        skip_formula_repair=args.skip_formula_repair,
    )
    if cached is not None:
        print(json.dumps(cached, ensure_ascii=False, indent=2))
        return

    started = time.perf_counter()
    if selected_backend == "mineru":
        from mineru_backend import convert_with_mineru

        summary = convert_with_mineru(
            input_pdf=input_pdf,
            output_dir=output_dir,
            preserve_charts=args.preserve_charts,
        )
    else:
        summary = asyncio.run(
            convert_with_paddle(input_pdf, output_dir, args.preserve_charts)
        )
    from text_hybrid import hybridize_markdown_text

    summary.update(
        hybridize_markdown_text(
            input_pdf=input_pdf,
            markdown_path=Path(str(summary["markdown"])),
            output_dir=output_dir,
        )
    )
    if selected_backend == "paddle" and not args.skip_formula_repair:
        from formula_repair import repair_markdown_formulas

        summary.update(
            repair_markdown_formulas(
                input_pdf=input_pdf,
                markdown_path=Path(str(summary["markdown"])),
                output_dir=output_dir,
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
    summary["backend"] = selected_backend
    summary["backend_version"] = selected_version
    summary["cache_hit"] = False
    summary["elapsed_seconds"] = round(time.perf_counter() - started, 3)
    _write_manifest(output_dir, cache_key, summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
