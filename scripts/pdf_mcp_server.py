from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any

from mcp.server.fastmcp import FastMCP


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONVERTER = PROJECT_ROOT / "scripts" / "convert_pdf.py"

mcp = FastMCP(
    "PaddleOCR PDF to Markdown",
    instructions=(
        "Convert local PDF files to Markdown with PaddleOCR-VL-1.6. "
        "Formula repair uses PP-FormulaNet_plus-L as a conservative second stage "
        "and emits an audit report for unresolved formulas."
    ),
)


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


@mcp.tool()
async def pdf_to_markdown(
    input_pdf: str,
    output_directory: str | None = None,
) -> dict[str, Any]:
    """Convert a local PDF with the fixed two-stage local workflow.

    The tool always preserves charts, compares PaddleOCR-VL-1.6 display math
    with PP-FormulaNet_plus-L, applies only confident fixes, keeps the raw
    Markdown, and writes an audit file for ambiguous formulas.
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
    # On Windows, nesting the converter's own STDIO MCP subprocess beneath this
    # server can deadlock if both layers use captured anonymous pipes. Redirect
    # converter logs to regular files so the two MCP protocol pipes stay isolated.
    with tempfile.TemporaryDirectory(prefix="paddleocr-pdf-mcp-") as temp_dir:
        stdout_path = Path(temp_dir) / "stdout.log"
        stderr_path = Path(temp_dir) / "stderr.log"
        with stdout_path.open("wb") as stdout_file, stderr_path.open("wb") as stderr_file:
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
    if completed.returncode != 0:
        details = (stderr or stdout).strip()[-8000:]
        raise RuntimeError(
            f"PDF conversion failed with exit code {completed.returncode}.\n{details}"
        )

    summary = _parse_summary(stdout)
    summary["workflow"] = "paddleocr-vl-1.6_then_pp-formulanet-plus-l"
    summary["preserve_charts"] = True
    summary["formula_repair_enabled"] = True
    summary["mcp_output_directory"] = str(destination)
    return summary


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
