import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import convert_pdf
from mineru_backend import _mineru_environment, annotated_markdown
from page_mapping import page_marker
from pdf_settings import Settings


class StandardTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.settings = Settings(self.root / "models", self.root / "default")
        self.enterContext(
            patch.object(convert_pdf, "load_settings", return_value=self.settings)
        )

    @patch.dict(
        os.environ,
        {
            "MINERU_DEVICE_MODE": "gpu",
            "CUDA_PATH": "C:/CUDA",
            "MINERU_MODEL_VLM_SERVER_URL": "https://example.invalid",
        },
    )
    def test_gpu_environment_uses_pytorch_cuda_device_name(self):
        env = _mineru_environment(self.settings)
        self.assertEqual(env["MINERU_DEVICE_MODE"], "cuda")
        self.assertEqual(env["CUDA_PATH"], "C:/CUDA")
        self.assertEqual(env["MINERU_MODEL_VLM_SERVER_URL"], "")
        self.assertEqual(env["MINERU_MODEL_SOURCE"], "local")
        self.assertEqual(env["HF_HUB_OFFLINE"], "1")
        self.assertEqual(env["USE_HUB_KERNELS"], "NO")
        self.assertEqual(env["MINERU_MODEL_SMALL_BACKEND"], "torch")
        self.assertEqual(env["MINERU_MODEL_VLM_ENGINE"], "lmdeploy")

    def test_page_markers_and_unchanged_content(self):
        text = "铸件 ZL101A 12.5 mm\n\n---\n\n<table>0.05</table>"
        result = SimpleNamespace(
            pages=[SimpleNamespace(page_idx=i) for i in range(2)],
            markdown=lambda add_markers, asset_base_url: text,
        )
        self.assertEqual(
            annotated_markdown(result, ["i", "2"]),
            page_marker(1, "i")
            + "\n\n铸件 ZL101A 12.5 mm\n\n"
            + page_marker(2, "2")
            + "\n\n<table>0.05</table>\n",
        )
        result.pages.reverse()
        with self.assertRaises(ValueError):
            annotated_markdown(result, ["i", "2"])

    def test_cache_and_failed_replacement(self):
        def fake(source, stage, asset_base, log):
            (stage / "result.md").write_text(page_marker(1, "1") + "\n内容", "utf-8")
            (stage / "images").mkdir()
            (stage / "images/sample.png").write_bytes(b"sample")

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("convert_pdf.run_worker", side_effect=fake) as run,
        ):
            folder = Path(tmp)
            source = folder / "测试.pdf"
            source.write_bytes(b"sample")
            out = folder / "out"
            initial = convert_pdf.convert(source, out)
            self.assertEqual(initial, convert_pdf.convert(source, out))
            self.assertEqual(run.call_count, 1)
            (out / "images/sample.png").unlink()
            convert_pdf.convert(source, out)
            self.assertEqual(run.call_count, 2)
            source.write_bytes(b"changed")
            run.side_effect = RuntimeError("worker failed")
            with self.assertRaises(RuntimeError):
                convert_pdf.convert(source, out)
            self.assertIn("内容", Path(initial["markdown"]).read_text("utf-8"))

    def test_reject_non_pdf(self):
        with self.assertRaises(ValueError):
            convert_pdf.convert(Path(__file__))

    def test_default_root_cache_and_explicit_override(self):
        def fake(source, stage, asset_base, log):
            (stage / "result.md").write_text(page_marker(1, "1") + "\nText\n", "utf-8")

        source = self.root / "sample.pdf"
        source.write_bytes(b"example")
        folder = f"sample-{convert_pdf.digest(source)[:12]}"
        with patch.object(convert_pdf, "run_worker", side_effect=fake) as worker:
            result = convert_pdf.convert(source)
            self.assertEqual(
                Path(result["markdown"]),
                self.settings.output_dir / folder / "sample.md",
            )
            self.assertEqual(convert_pdf.convert(source), result)
            self.assertEqual(worker.call_count, 1)
            marker = self.settings.model_dir / "MinerU-small" / ".mineru_complete"
            marker.parent.mkdir(parents=True)
            marker.write_text("new weights", "utf8")
            convert_pdf.convert(source)
            self.assertEqual(worker.call_count, 2)
            explicit = self.root / "explicit"
            self.assertEqual(
                Path(convert_pdf.convert(source, explicit)["markdown"]),
                explicit / "sample.md",
            )
            self.assertEqual(
                Path(convert_pdf.convert(source, batch_root=explicit)["markdown"]),
                explicit / folder / "sample.md",
            )

    def test_batch_continues_and_separates_identical_names(self):
        def fake(source, stage, asset_base, log):
            (stage / "result.md").write_text(
                page_marker(1, "1") + "\n" + source.read_text(), "utf8"
            )

        seen = []

        def group(jobs):
            for job in jobs:
                seen.append(job[0])
                fake(*job, None)
            return [""] * len(jobs)

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("convert_pdf.run_group", side_effect=group),
        ):
            root = Path(tmp)
            a, b = [root / folder / "book.pdf" for folder in ("a", "b")]
            for path in (a, b):
                path.parent.mkdir()
                path.write_text(path.parent.name)
            inputs = [a, root / "missing.pdf", b, a]
            items = convert_pdf.convert_batch(inputs, root / "out")
            self.assertEqual(
                [item["input_pdf"] for item in items], list(map(str, inputs))
            )
            self.assertEqual(
                [x["status"] for x in items], ["ready", "failed", "ready", "ready"]
            )
            self.assertNotEqual(items[0]["markdown"], items[2]["markdown"])
            self.assertEqual(items[0]["markdown"], items[3]["markdown"])
            # Windows runners may give tempfile an 8.3 path. The worker sees
            # resolved paths, while callers receive their original spellings.
            self.assertCountEqual(seen, [a.resolve(), b.resolve()])
