from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from convert_pdf import prepare_conversion
from mcp.server.fastmcp import FastMCP
from mineru_service import MinerUService

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONVERTER = PROJECT_ROOT / "scripts" / "convert_pdf.py"

mcp = FastMCP(
    "PaddleOCR PDF to Markdown",
    instructions=(
        "Automatically convert local PDFs to reliable Markdown. The workflow "
        "uses native text when trustworthy, OCR for document structure and "
        "images, and a conservative second stage for formulas."
    ),
)

_conversion_locks: dict[str, asyncio.Lock] = {}
_mineru_service = MinerUService()


def _parse_summary(stdout: str) -> dict[str, Any]:
    stripped = stdout.strip()
    try:
        parsed = json.loads(stripped)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    # Some Paddle components may write progress messages to stdout. Search from
    # the end so the converter's final JSON document still remains recoverable.
    for index in reversed([i for i, char in enumerate(stripped) if char == "{"]):
        try:
            parsed = json.loads(stripped[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    raise RuntimeError("The PDF converter did not emit a JSON summary.")


def _public_summary(summary: dict[str, Any]) -> dict[str, Any]:
    """Return only what a caller needs to consume the automatic result."""
    status = str(summary.get("quality_status", "review_required"))
    public: dict[str, Any] = {
        "markdown": str(summary["markdown"]),
        "status": status,
    }
    review = summary.get("review")
    if status == "review_required" and review:
        public["review"] = str(review)
    return public


@mcp.tool()
async def pdf_to_markdown(
    input_pdf: str,
    output_directory: str | None = None,
) -> dict[str, Any]:
    """Automatically convert a local PDF into a quality-checked Markdown artifact.

    The caller supplies only the PDF and, optionally, an output directory. The
    workflow chooses native, OCR, or hybrid processing internally. MinerU
    results include PDF page markers in the Markdown. A review file is returned
    only when ambiguity remains.
    """
    source = Path(input_pdf).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"Input PDF not found: {source}")
    if source.suffix.lower() != ".pdf":
        raise ValueError(f"Input is not a PDF: {source}")

    if output_directory:
        destination = Path(output_directory).expanduser().resolve()
    else:
        destination = PROJECT_ROOT / "output" / "pdf" / f"{source.stem}_two_stage"

    command = [
        sys.executable,
        str(CONVERTER),
        "--input",
        str(source),
        "--output-dir",
        str(destination),
        "--preserve-charts",
    ]

    env = os.environ.copy()
    env.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
    env.pop("MINERU_API_URL", None)
    # On Windows, nesting the converter's own STDIO MCP subprocess beneath this
    # server can deadlock if both layers use captured anonymous pipes. Redirect
    # converter logs to regular files so the two MCP protocol pipes stay isolated.
    lock = _conversion_locks.setdefault(str(destination).lower(), asyncio.Lock())
    async with lock:
        selection, _, _, cached = await asyncio.to_thread(
            prepare_conversion,
            source,
            destination,
            os.environ.get("PDF_MCP_BACKEND", "auto"),
            True,
            False,
            os.environ.get("PDF_MCP_DEVICE", "auto"),
        )
        if cached is not None:
            return _public_summary(cached)
        command.extend(
            [
                "--backend",
                selection.backend,
                "--device",
                selection.device,
            ]
        )

        mineru_lease = None
        if selection.uses_reusable_mineru_service:
            try:
                mineru_lease = await asyncio.to_thread(_mineru_service.acquire)
                env["MINERU_API_URL"] = mineru_lease.base_url
            except Exception as exc:
                # Preserve the existing one-shot path if the reusable API cannot
                # start. The converter will launch its own temporary local API.
                print(
                    f"Reusable MinerU API unavailable; using one-shot mode: {exc}",
                    file=sys.stderr,
                )

        try:
            with tempfile.TemporaryDirectory(prefix="pdf-mcp-") as temp_dir:
                stdout_path = Path(temp_dir) / "stdout.log"
                stderr_path = Path(temp_dir) / "stderr.log"
                with (
                    stdout_path.open("wb") as stdout_file,
                    stderr_path.open("wb") as stderr_file,
                ):
                    completed = await asyncio.to_thread(
                        subprocess.run,
                        command,
                        cwd=str(PROJECT_ROOT),
                        env=env,
                        stdin=subprocess.DEVNULL,
                        stdout=stdout_file,
                        stderr=stderr_file,
                        timeout=1800,
                        check=False,
                    )
                stdout = stdout_path.read_text(encoding="utf-8", errors="replace")
                stderr = stderr_path.read_text(encoding="utf-8", errors="replace")
        finally:
            if mineru_lease is not None:
                await asyncio.to_thread(mineru_lease.release)
    if completed.returncode != 0:
        details = (stderr or stdout).strip()[-8000:]
        raise RuntimeError(
            f"PDF conversion failed with exit code {completed.returncode}.\n{details}"
        )

    return _public_summary(_parse_summary(stdout))


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
