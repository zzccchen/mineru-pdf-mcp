from __future__ import annotations

import asyncio
from datetime import timedelta
import os
from pathlib import Path
import tempfile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import Image, ImageDraw


async def main() -> None:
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

    with tempfile.TemporaryDirectory(prefix="paddleocr-vl-e2e-") as temp_dir:
        image_path = Path(temp_dir) / "sample.png"
        image = Image.new("RGB", (1200, 500), "white")
        draw = ImageDraw.Draw(image)
        draw.text((80, 80), "PaddleOCR VL 1.6", fill="black", font_size=72)
        draw.text((80, 220), "Local MCP inference test", fill="black", font_size=54)
        image.save(image_path)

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
                        "input_data": str(image_path),
                        "return_images": False,
                    },
                )

    text = "\n".join(
        item.text for item in result.content if getattr(item, "type", None) == "text"
    )
    print(text)
    if result.isError:
        raise RuntimeError("MCP returned an error result.")
    if "PaddleOCR" not in text or "inference test" not in text:
        raise RuntimeError("Expected sample text was not found in OCR output.")
    print("End-to-end local GPU inference passed.")


if __name__ == "__main__":
    asyncio.run(main())
