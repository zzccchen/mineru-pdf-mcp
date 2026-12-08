from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import pdf_mcp_server


class ToolTests(unittest.IsolatedAsyncioTestCase):
    async def test_mcp_surface(self):
        self.assertEqual(pdf_mcp_server.mcp.name, "MinerU · 本地 PDF 转 Markdown")
        self.assertIn("本机离线", pdf_mcp_server.mcp.instructions)
        tools = await pdf_mcp_server.mcp.list_tools()
        for tool in tools:
            self.assertIn("MinerU", tool.description)
        self.assertEqual(
            {t.name for t in tools}, {"pdf_to_markdown", "pdf_batch_to_markdown"}
        )
        by_name = {t.name: t for t in tools}
        self.assertEqual(
            set(by_name["pdf_batch_to_markdown"].inputSchema["properties"]),
            {"input_pdfs", "output_directory"},
        )
        self.assertEqual(
            set(by_name["pdf_to_markdown"].inputSchema["properties"]),
            {"input_pdf", "output_directory"},
        )
        self.assertIn("Standard", by_name["pdf_to_markdown"].description)

    @patch("pdf_mcp_server.convert")
    async def test_output_directory(self, convert):
        pdf_mcp_server.pdf_to_markdown("example.pdf", "export")
        convert.assert_called_once_with(Path("example.pdf"), Path("export"))
