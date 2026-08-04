from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from text_hybrid import (  # noqa: E402
    _reconcile_small_replacements,
    _restore_native_spacing,
    hybridize_markdown_text,
)


class TextHybridTests(unittest.TestCase):
    def test_small_word_substitution_is_corrected_without_reformatting(self) -> None:
        ocr = "The saved effort was offset by resulting loading, rendering, and inspection."
        native = "The saved effort was offset by result loading, rendering, and inspection."

        self.assertEqual(_reconcile_small_replacements(ocr, native), native)

    def test_native_missing_space_recovery_avoids_single_letter_splits(self) -> None:
        native = "three layers and two rendering pipelinesthat share a camera"
        ocr = "three layers and two rendering pipelines that share a camera"

        restored = _restore_native_spacing(native, ocr)

        self.assertIn("three layers", restored)
        self.assertNotIn("layer s", restored)
        self.assertIn("pipelines that", restored)

    def test_born_digital_prose_uses_native_text_and_preserves_structure(self) -> None:
        native = """I. INTRODUCTION
The baseline system requires users to infer the required timesteps from technical VTK filenames and open the corresponding files separately. This operation creates unnecessary visual search and state retention demands for scientific visualization users.
E. System Implementation
The interaction-control layer coordinates result selection, camera synchronization, shared temperature scale, threshold highlighting, and shared clipping. The presentation layer provides selection controls, dual VTK views, and a shared legend for comparison.
Additional evaluation text ensures that this synthetic page has a complete and reliable native text layer for automatic document classification and conservative paragraph alignment.
REFERENCES
[1] Example reference.
"""
        markdown = """<!-- pdf-page: 1; page-label: i -->

# Example

### I. INTRODUCTION

The baseline system requires users to infer the required timesteps from technical VTK大国名名名 and open the corresponding files separately. This operation creates unnecessary visual search and state retention demands for scientific visualization users.

### E. System Implementation

The interaction-control layer coordinates unrelated generated data and interaction of the data layer. The presentation layer provides a shared legend for comparison.

$$ x = 1 $$

## REFERENCES

[1] Example reference.
"""
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            pdf_path = root / "sample.pdf"
            markdown_path = root / "sample.md"
            pdf_path.write_bytes(b"test fixture")
            markdown_path.write_text(markdown, encoding="utf-8")

            with patch("text_hybrid._extract_native_pages", return_value=[native]):
                result = hybridize_markdown_text(pdf_path, markdown_path, root)

            final = markdown_path.read_text(encoding="utf-8")
            self.assertEqual(result["document_type"], "born_digital")
            self.assertGreaterEqual(result["text_blocks_replaced"], 2)
            self.assertIn("technical VTK filenames", final)
            self.assertNotIn("大国名名名", final)
            self.assertIn("camera synchronization", final)
            self.assertIn("<!-- pdf-page: 1; page-label: i -->", final)
            self.assertIn("$$ x = 1 $$", final)
            self.assertIn("## REFERENCES", final)

    def test_scanned_document_keeps_ocr_markdown(self) -> None:
        markdown = "# Scanned page\n\nRecognized OCR text remains authoritative here.\n"
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            pdf_path = root / "scan.pdf"
            markdown_path = root / "scan.md"
            pdf_path.write_bytes(b"test fixture")
            markdown_path.write_text(markdown, encoding="utf-8")

            with patch("text_hybrid._extract_native_pages", return_value=[""]):
                result = hybridize_markdown_text(pdf_path, markdown_path, root)

            self.assertEqual(result["document_type"], "scanned")
            self.assertEqual(markdown_path.read_text(encoding="utf-8"), markdown)


if __name__ == "__main__":
    unittest.main()
