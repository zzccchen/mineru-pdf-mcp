from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from convert_pdf import (  # noqa: E402
    _cache_key,
    _cleanup_success_artifacts,
    _load_cached_summary,
    _write_manifest,
    prepare_conversion,
    resolve_backend,
)
from conversion_artifacts import sync_referenced_images  # noqa: E402
from mineru_backend import (  # noqa: E402
    MINERU_EXE,
    _find_markdown,
    _mineru_command,
    _mineru_environment,
)


class BackendSelectionTests(unittest.TestCase):
    @patch("mineru_backend.mineru_is_available", return_value=True)
    def test_auto_prefers_mineru_when_installed(self, _available: object) -> None:
        self.assertEqual(resolve_backend("auto"), "mineru")

    @patch("mineru_backend.mineru_is_available", return_value=False)
    def test_auto_falls_back_to_paddle(self, _available: object) -> None:
        self.assertEqual(resolve_backend("auto"), "paddle")

    @patch("mineru_backend.mineru_is_available", return_value=False)
    def test_explicit_missing_mineru_fails(self, _available: object) -> None:
        with self.assertRaises(FileNotFoundError):
            resolve_backend("mineru")


class ConversionCacheTests(unittest.TestCase):
    def test_debug_retention_is_part_of_cache_key(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "source.pdf"
            source.write_bytes(b"pdf")
            with patch.dict(
                "os.environ", {"PDF_MCP_KEEP_DEBUG_ARTIFACTS": "0"}
            ):
                lean = _cache_key(source, "mineru", "3.4.4", True, False)
            with patch.dict(
                "os.environ", {"PDF_MCP_KEEP_DEBUG_ARTIFACTS": "1"}
            ):
                debug = _cache_key(source, "mineru", "3.4.4", True, False)

            self.assertFalse(lean["keep_debug_artifacts"])
            self.assertTrue(debug["keep_debug_artifacts"])
            self.assertNotEqual(lean, debug)

    def test_manifest_hit_requires_matching_source_and_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source.pdf"
            output = root / "output"
            output.mkdir()
            source.write_bytes(b"pdf-v1")
            markdown = output / "source.md"
            markdown.write_text("# Result\n", encoding="utf-8")
            key = _cache_key(source, "mineru", "3.4.4", True, False)
            summary = {
                "markdown": str(markdown),
                "quality_status": "ready",
                "cache_hit": False,
            }
            _write_manifest(output, key, summary)

            cached = _load_cached_summary(output, key)
            self.assertIsNotNone(cached)
            assert cached is not None
            self.assertTrue(cached["cache_hit"])

            source.write_bytes(b"pdf-v2")
            changed_key = _cache_key(source, "mineru", "3.4.4", True, False)
            self.assertIsNone(_load_cached_summary(output, changed_key))

    def test_missing_markdown_invalidates_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source.pdf"
            output = root / "output"
            output.mkdir()
            source.write_bytes(b"pdf")
            key = _cache_key(source, "mineru", "3.4.4", True, False)
            _write_manifest(
                output,
                key,
                {
                    "markdown": str(output / "missing.md"),
                    "quality_status": "ready",
                },
            )
            self.assertIsNone(_load_cached_summary(output, key))

    def test_missing_referenced_image_invalidates_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source.pdf"
            output = root / "output"
            output.mkdir()
            source.write_bytes(b"pdf")
            markdown = output / "source.md"
            markdown.write_text("![Figure](images/figure.jpg)\n", encoding="utf-8")
            key = _cache_key(source, "mineru", "3.4.4", True, False)
            _write_manifest(
                output,
                key,
                {"markdown": str(markdown), "quality_status": "ready"},
            )

            self.assertIsNone(_load_cached_summary(output, key))
            images = output / "images"
            images.mkdir()
            (images / "figure.jpg").write_bytes(b"image")
            self.assertIsNotNone(_load_cached_summary(output, key))

    @patch("convert_pdf.backend_version", return_value="3.4.4")
    @patch("convert_pdf.resolve_backend", return_value="mineru")
    def test_prepare_conversion_exposes_cache_hit(
        self, _backend: object, _version: object
    ) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source.pdf"
            output = root / "output"
            output.mkdir()
            source.write_bytes(b"pdf")
            markdown = output / "source.md"
            markdown.write_text("# Result\n", encoding="utf-8")
            key = _cache_key(source, "mineru", "3.4.4", True, False)
            _write_manifest(
                output,
                key,
                {"markdown": str(markdown), "quality_status": "ready"},
            )

            backend, version, prepared_key, cached = prepare_conversion(
                source, output, "auto", True, False
            )

            self.assertEqual((backend, version), ("mineru", "3.4.4"))
            self.assertEqual(prepared_key, key)
            self.assertIsNotNone(cached)


class MinerUArtifactTests(unittest.TestCase):
    def test_only_referenced_images_are_copied(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            output = root / "output"
            (source / "images").mkdir(parents=True)
            (output / "images").mkdir(parents=True)
            (source / "images" / "keep.jpg").write_bytes(b"keep")
            (source / "images" / "unused.jpg").write_bytes(b"unused")
            (output / "images" / "stale.jpg").write_bytes(b"stale")
            markdown = (
                "![Keep](images/keep.jpg)\n"
                "![Remote](https://example.com/remote.jpg)\n"
            )

            count = sync_referenced_images(markdown, source, output)

            self.assertEqual(count, 1)
            self.assertEqual((output / "images" / "keep.jpg").read_bytes(), b"keep")
            self.assertFalse((output / "images" / "unused.jpg").exists())
            self.assertFalse((output / "images" / "stale.jpg").exists())

    @patch.dict("os.environ", {"PDF_MCP_KEEP_DEBUG_ARTIFACTS": "0"})
    def test_success_cleanup_removes_debug_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pdf = root / "paper.pdf"
            output = root / "output"
            output.mkdir()
            pdf.write_bytes(b"pdf")
            (output / "paper.md").write_text("# Result\n", encoding="utf-8")
            (output / "mineru_work").mkdir()
            paths = {
                "mineru_stdout": output / "mineru.stdout.log",
                "mineru_stderr": output / "mineru.stderr.log",
                "native_text": output / "paper.native.txt",
                "ocr_raw_markdown": output / "paper.ocr.raw.md",
                "text_quality_report": output / "text_quality_report.json",
            }
            for path in paths.values():
                path.write_text("debug", encoding="utf-8")
            summary = {key: str(path) for key, path in paths.items()}
            summary["mineru_artifacts"] = str(output / "mineru_work")

            _cleanup_success_artifacts(pdf, output, summary)

            self.assertTrue((output / "paper.md").is_file())
            self.assertFalse((output / "mineru_work").exists())
            self.assertTrue(all(not path.exists() for path in paths.values()))
            self.assertTrue(all(field not in summary for field in paths))
            self.assertNotIn("mineru_artifacts", summary)

    @patch.dict("os.environ", {"PDF_MCP_KEEP_DEBUG_ARTIFACTS": "1"})
    def test_debug_retention_keeps_success_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pdf = root / "paper.pdf"
            output = root / "output"
            output.mkdir()
            pdf.write_bytes(b"pdf")
            work = output / "mineru_work"
            work.mkdir()
            summary = {"mineru_artifacts": str(work)}

            _cleanup_success_artifacts(pdf, output, summary)

            self.assertTrue(work.is_dir())
            self.assertIn("mineru_artifacts", summary)

    @patch.dict("os.environ", {"CUDA_PATH": ""})
    def test_empty_cuda_path_is_rediscovered(self) -> None:
        environment = _mineru_environment()
        cuda_path = Path(environment["CUDA_PATH"])
        self.assertNotEqual(cuda_path, Path("."))
        self.assertTrue((cuda_path / "bin").is_dir())

    def test_find_markdown_prefers_exact_stem(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            nested = root / "document" / "hybrid_auto"
            nested.mkdir(parents=True)
            expected = nested / "document.md"
            expected.write_text("# Document\n", encoding="utf-8")
            self.assertEqual(_find_markdown(root, "document"), expected)

    def test_find_markdown_rejects_ambiguous_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "a.md").write_text("a", encoding="utf-8")
            (root / "b.md").write_text("b", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                _find_markdown(root, "document")

    def test_command_uses_reusable_api_when_provided(self) -> None:
        command = _mineru_command(
            Path("paper.pdf"),
            Path("work"),
            preserve_charts=True,
            api_url="http://127.0.0.1:8765/",
        )

        self.assertEqual(command[0], str(MINERU_EXE))
        self.assertEqual(command[-2:], ["--api-url", "http://127.0.0.1:8765"])

    def test_command_omits_api_url_in_one_shot_mode(self) -> None:
        command = _mineru_command(
            Path("paper.pdf"), Path("work"), preserve_charts=False
        )

        self.assertNotIn("--api-url", command)


if __name__ == "__main__":
    unittest.main()
