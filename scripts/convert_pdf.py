"""Local conversion shared by the CLI and MCP."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import time
import tempfile

from filelock import FileLock
from mineru_backend import MODEL_DIR
from standard_worker import run_worker, stop_worker
from page_mapping import markdown_has_page_markers, PAGE_MARKER_PATTERN

PROFILE = "mineru-4.3.0-standard-auto-lmdeploy-0.18.0-v2"


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def convert(
    source: Path, output: Path | None = None, *, batch_root: Path | None = None
) -> dict[str, str]:
    source = source.expanduser().resolve()
    if source.suffix.lower() != ".pdf" or not source.is_file():
        raise ValueError(f"Expected an existing local PDF: {source}")
    key = digest(source)
    weights = {
        str(p.relative_to(MODEL_DIR)): digest(p)
        for p in MODEL_DIR.glob("MinerU*/.mineru*")
        if p.is_file()
    }
    dest = (
        (
            output
            or (batch_root or Path("E:/PDFData/ocr/mineru-4.3"))
            / f"{source.stem}-{key[:12]}"
        )
        .expanduser()
        .resolve()
    )
    meta = dest / ".pdf_mcp"
    meta.mkdir(parents=True, exist_ok=True)
    md = dest / (source.stem + ".md")
    manifest = meta / (source.stem + ".json")
    response = {"markdown": str(md), "status": "ready"}
    with FileLock(str(manifest.with_suffix(".lock")), timeout=1800):
        if manifest.exists():
            try:
                old = json.loads(manifest.read_text("utf-8"))
                if (
                    old["profile"] == PROFILE
                    and old["weights"] == weights
                    and old["sha256"] == key
                    and markdown_has_page_markers(md, old["pages"])
                    and digest(md) == old["markdown_sha256"]
                    and all((dest / name).is_file() for name in old["assets"])
                ):
                    return response
            except (ValueError, KeyError, OSError, TypeError):
                pass
        log = meta / (source.stem + ".log")
        with tempfile.TemporaryDirectory(dir=meta) as scratch:
            stage = Path(scratch)
            run_worker(source, stage, "assets-" + key[:16], log)
            result = stage / "result.md"
            count = len(PAGE_MARKER_PATTERN.findall(result.read_text("utf-8")))
            if not markdown_has_page_markers(result, count) or digest(source) != key:
                raise RuntimeError(
                    "Page validation failed or PDF changed during conversion"
                )
            assets = []
            for path in stage.rglob("*"):
                if path.is_file() and path != result:
                    name = path.relative_to(stage)
                    (dest / name).parent.mkdir(parents=True, exist_ok=True)
                    path.replace(dest / name)
                    assets.append(name.as_posix())
            record = dict(
                profile=PROFILE,
                weights=weights,
                sha256=key,
                pages=count,
                assets=assets,
                markdown_sha256=digest(result),
            )
            temp = stage / "manifest.json"
            temp.write_text(json.dumps(record, indent=2), encoding="utf-8")
            result.replace(md)
            temp.replace(manifest)
        log.unlink(missing_ok=True)
    return response


def convert_batch(sources: list[Path], output: Path | None = None) -> list[dict]:
    """Use a separate directory per input, including files with the same name."""
    if not sources:
        raise ValueError("At least one PDF is required")
    results = []
    for source in sources:
        started = time.monotonic()
        try:
            result = convert(source, batch_root=output)
        except Exception as exc:
            result = {"status": "failed", "error": str(exc)}
        results.append(
            dict(
                input_pdf=str(source),
                **result,
                seconds=round(time.monotonic() - started, 3),
            )
        )
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--input", nargs="+", type=Path)
    action.add_argument("--release", action="store_true")
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    if args.release:
        stop_worker()
    elif len(args.input) == 1:
        print(json.dumps(convert(args.input[0], args.output_dir), ensure_ascii=False))
    else:
        results = convert_batch(args.input, args.output_dir)
        print(json.dumps(results, ensure_ascii=False, indent=2))
        if any(r["status"] == "failed" for r in results):
            raise SystemExit(1)
