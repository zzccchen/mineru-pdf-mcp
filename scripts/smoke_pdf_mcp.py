from __future__ import annotations

import argparse
import asyncio
from datetime import timedelta
import os
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Smoke-test the MinerU PDF MCP.")
    parser.add_argument(
        "--input",
        type=Path,
        help="Optionally run a real conversion after checking tool discovery.",
    )
    return parser.parse_args()


async def main(input_pdf: Path | None) -> None:
    project_root = Path(__file__).resolve().parents[1]
    launcher = project_root / "scripts" / "pdf_mcp_server.py"
    server = StdioServerParameters(
        command=sys.executable,
        args=["-X", "utf8", str(launcher)],
        env={
            k: v
            for k, v in os.environ.items()
            if k.startswith("PDF_MCP_") or k in ("CUDA_PATH", "CUDA_VISIBLE_DEVICES")
        },
        cwd=project_root,
    )

    async with stdio_client(server) as (read_stream, write_stream):
        async with ClientSession(
            read_stream,
            write_stream,
            read_timeout_seconds=timedelta(seconds=86400 if input_pdf else 30),
        ) as session:
            info = await session.initialize()
            if info.serverInfo.name != "mineru-pdf-mcp" or "Standard" not in (
                info.instructions or ""
            ):
                raise RuntimeError("Unexpected MinerU service name or instructions")
            tools = await session.list_tools()

            names = [tool.name for tool in tools.tools]
            print(f"MinerU PDF MCP initialized successfully. Tools: {', '.join(names)}")
            if sorted(names) != ["pdf_batch_to_markdown", "pdf_to_markdown"]:
                raise RuntimeError(f"Unexpected MinerU PDF MCP tools: {names}")
            for tool in tools.tools:
                source = "input_pdf" if tool.name == "pdf_to_markdown" else "input_pdfs"
                if set(tool.inputSchema["properties"]) != {source, "output_directory"}:
                    raise RuntimeError(f"Unexpected parameters for {tool.name}")
                if tool.inputSchema.get("required") != [source]:
                    raise RuntimeError(f"Unexpected required arguments for {tool.name}")

            if input_pdf is not None:
                result = await session.call_tool(
                    "pdf_to_markdown",
                    {
                        "input_pdf": str(input_pdf.resolve()),
                        "output_directory": str(
                            project_root / "tmp" / "pdfs" / "mcp-smoke-output"
                        ),
                    },
                )
                if result.isError:
                    details = "\n".join(
                        item.text
                        for item in result.content
                        if getattr(item, "type", None) == "text"
                    )
                    raise RuntimeError(details or "MinerU PDF MCP conversion failed.")
                data = result.structuredContent or {}
                if (
                    data.get("status") != "ready"
                    or not Path(data["markdown"]).is_file()
                ):
                    raise RuntimeError(f"Invalid MCP result: {data}")
                print(data)


if __name__ == "__main__":
    args = parse_args()
    asyncio.run(main(args.input))
