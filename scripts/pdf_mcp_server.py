from pathlib import Path

from mcp.server.fastmcp import FastMCP
from convert_pdf import convert, convert_batch

mcp = FastMCP(
    "MinerU · 本地 PDF 转 Markdown",
    instructions=(
        "使用 MinerU 4.3 Standard 在本机离线解析电子版、扫描版和混合 PDF。"
        "自动选择原生文字层或 OCR，提取正文、表格和公式，保留图片与 PDF 页码。"
        "单份文件用 pdf_to_markdown，多份文件用 pdf_batch_to_markdown。"
    ),
)


@mcp.tool()
def pdf_to_markdown(
    input_pdf: str, output_directory: str | None = None
) -> dict[str, str]:
    """将一份本地 PDF 转为 Markdown，使用 MinerU 4.3 Standard 自动选择文字层或 OCR。

    input_pdf 为本地 PDF 路径，output_directory 可指定输出目录。
    返回 Markdown 绝对路径和导出状态。正文包含原始 PDF 页码标记和相对图片链接。
    ready 表示导出成功，关键数值和公式仍需对照原页核实。
    """
    return convert(
        Path(input_pdf), Path(output_directory) if output_directory else None
    )


@mcp.tool()
def pdf_batch_to_markdown(
    input_pdfs: list[str], output_directory: str | None = None
) -> dict[str, list[dict[str, str | float]]]:
    """批量将本地 PDF 转为 Markdown，复用 MinerU 4.3 Standard 模型。

    input_pdfs 为路径列表，output_directory 可指定输出根目录。每份文件使用独立子目录。
    按输入顺序返回各文件的状态、耗时和 Markdown 路径或错误。单份失败后继续处理。
    预计超过 30 分钟的批次请使用命令行。
    """
    return {
        "results": convert_batch(
            [Path(p) for p in input_pdfs],
            Path(output_directory) if output_directory else None,
        )
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")
