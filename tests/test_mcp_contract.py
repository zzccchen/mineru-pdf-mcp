from __future__ import annotations

from pathlib import Path
import sys
import unittest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from pdf_mcp_server import _public_summary  # noqa: E402


class McpContractTests(unittest.TestCase):
    def test_ready_response_is_minimal(self) -> None:
        result = _public_summary(
            {
                "markdown": "C:/output/final.md",
                "quality_status": "ready",
                "characters": 1000,
                "images": 4,
                "formula_report": "C:/output/formulas.json",
                "review": None,
            }
        )

        self.assertEqual(
            result, {"markdown": "C:/output/final.md", "status": "ready"}
        )

    def test_review_path_is_exposed_only_when_needed(self) -> None:
        result = _public_summary(
            {
                "markdown": "C:/output/final.md",
                "quality_status": "review_required",
                "review": "C:/output/conversion_review.md",
            }
        )

        self.assertEqual(
            result,
            {
                "markdown": "C:/output/final.md",
                "status": "review_required",
                "review": "C:/output/conversion_review.md",
            },
        )

    def test_mineru_page_map_is_exposed(self) -> None:
        result = _public_summary(
            {
                "markdown": "C:/output/final.md",
                "page_map": "C:/output/page_map.json",
                "quality_status": "ready",
                "review": None,
            }
        )

        self.assertEqual(
            result,
            {
                "markdown": "C:/output/final.md",
                "page_map": "C:/output/page_map.json",
                "status": "ready",
            },
        )


if __name__ == "__main__":
    unittest.main()
