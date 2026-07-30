from __future__ import annotations

import argparse
import asyncio
import base64
from datetime import timedelta
import json
import os
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


MIME_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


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
    return parser.parse_args()


async def convert(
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
    }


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
    summary = asyncio.run(convert(input_pdf, output_dir, args.preserve_charts))
    from text_hybrid import hybridize_markdown_text

    summary.update(
        hybridize_markdown_text(
            input_pdf=input_pdf,
            markdown_path=Path(str(summary["markdown"])),
            output_dir=output_dir,
        )
    )
    if not args.skip_formula_repair:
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
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
