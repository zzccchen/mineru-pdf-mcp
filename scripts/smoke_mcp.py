from __future__ import annotations

import asyncio
from datetime import timedelta
import os
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main() -> None:
    project_root = Path(__file__).resolve().parents[1]
    python_exe = project_root / ".venv" / "Scripts" / "python.exe"
    launcher = project_root / "scripts" / "run_mcp.py"
    if not python_exe.is_file():
        raise FileNotFoundError(f"Python executable not found: {python_exe}")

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
            tools = await session.list_tools()

    names = [tool.name for tool in tools.tools]
    print(f"MCP initialized successfully. Tools: {', '.join(names)}")
    if "paddleocr_vl" not in names:
        raise RuntimeError("Expected MCP tool 'paddleocr_vl' was not exposed.")


if __name__ == "__main__":
    asyncio.run(main())
