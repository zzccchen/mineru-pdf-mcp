"""Local conversion shared by the CLI and MCP."""

from __future__ import annotations

import argparse
from concurrent.futures import Future, ThreadPoolExecutor
from threading import Lock
from queue import SimpleQueue
import hashlib
import json
import os
from pathlib import Path
import time
import tempfile

from filelock import FileLock
from mineru_backend import MAX_FILES
from pdf_settings import load_settings
from standard_worker import run_worker, stop_worker, run_group, CALL_TIMEOUT
from page_mapping import markdown_has_page_markers, PAGE_MARKER_PATTERN

PROFILE = "mineru-4.3.0-standard-auto-lmdeploy-0.18.0-native-v3"
_directory_lock = Lock()


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def convert(
    source: Path,
    output: Path | None = None,
    *,
    batch_root: Path | None = None,
    submit=None,
) -> dict[str, str]:
    source = source.expanduser().resolve()
    if source.suffix.lower() != ".pdf" or not source.is_file():
        raise ValueError(f"Expected an existing local PDF: {source}")
    settings = load_settings()
    key = digest(source)
    weights = {
        str(p.relative_to(settings.model_dir)): digest(p)
        for p in settings.model_dir.glob("MinerU*/.mineru*")
        if p.is_file()
    }
    root = batch_root or settings.output_dir
    dest = Path(
        os.path.abspath((output or root / f"{source.stem}-{key[:12]}").expanduser())
    )
    meta = dest / ".pdf_mcp"
    # Concurrent recursive mkdir calls on a new Windows output root can fail
    # with access denied even with exist_ok=True. Keep hashing and parsing parallel.
    with _directory_lock:
        meta.mkdir(parents=True, exist_ok=True)
    md = dest / (source.stem + ".md")
    manifest = meta / (source.stem + ".json")
    response = {"markdown": str(md), "status": "ready"}
    with FileLock(str(manifest.with_suffix(".lock")), timeout=CALL_TIMEOUT):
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
            (submit or run_worker)(source, stage, "assets-" + key[:16], log)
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
    # Only cache misses join the GPU queue. Each thread owns its output lock
    # and staging area until its own result is published.
    pending = SimpleQueue()
    dispatch = Lock()

    def submit(source, stage, base, log):
        future = Future()
        pending.put(((source, stage, base), future))
        with dispatch:
            if not future.done():
                time.sleep(0.04)
                batch = []
                while not pending.empty():
                    batch.append(pending.get())
                try:
                    errors = run_group([job for job, _ in batch])
                    if len(errors) != len(batch):
                        raise RuntimeError("MinerU returned an incomplete batch")
                except Exception as exc:
                    for _, f in batch:
                        f.set_exception(exc)
                else:
                    for (_, f), error in zip(batch, errors, strict=True):
                        f.set_result(error)
        error = future.result()
        if error:
            log.write_text(error, "utf8")
            raise RuntimeError(f"MinerU conversion failed. See {log}")

    def process(source):
        started = time.monotonic()
        try:
            result = convert(source, batch_root=output, submit=submit)
        except Exception as exc:
            result = {"status": "failed", "error": str(exc)}
        return dict(
            input_pdf=str(source),
            **result,
            seconds=round(time.monotonic() - started, 3),
        )

    with ThreadPoolExecutor(max_workers=MAX_FILES) as pool:
        return list(pool.map(process, sources))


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
