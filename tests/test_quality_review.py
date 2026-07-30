from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from quality_review import write_conversion_review  # noqa: E402


class QualityReviewTests(unittest.TestCase):
    def test_ready_result_does_not_create_redundant_review_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "text_quality_report.json").write_text(
                json.dumps({"decisions": []}), encoding="utf-8"
            )
            (root / "formula_repair_report.json").write_text(
                json.dumps({"formulas": []}), encoding="utf-8"
            )

            result = write_conversion_review(root)

            self.assertEqual(result, {"quality_status": "ready", "review": None})
            self.assertFalse((root / "conversion_review.md").exists())

    def test_ambiguous_item_creates_one_unified_review_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "text_quality_report.json").write_text(
                json.dumps(
                    {
                        "decisions": [
                            {
                                "block": 3,
                                "action": "review",
                                "similarity": 0.2,
                                "ocr_preview": "OCR text",
                                "native_preview": "Native text",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            result = write_conversion_review(root)

            self.assertEqual(result["quality_status"], "review_required")
            review_path = Path(str(result["review"]))
            self.assertTrue(review_path.is_file())
            self.assertIn("Block 3", review_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
