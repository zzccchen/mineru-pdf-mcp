"""GPU-independent checks of concurrency, long documents and memory pressure."""

import asyncio
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from pypdf import PdfWriter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import mineru_backend as backend
from pdf_settings import Settings


class ScheduleTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.enterContext(patch.dict(os.environ))
        self.free = self.enterContext(
            patch.object(backend, "free_memory", return_value=31)
        )
        self.parse = self.enterContext(patch.object(backend, "parse_document"))
        self.settings = Settings(self.root / "models", self.root / "output")
        self.scheduler = backend.Scheduler(self.settings)
        os.environ.pop(backend.WINDOW_ENV, None)

    def job(self, name, pages):
        pdf = self.root / (name + ".pdf")
        writer = PdfWriter()
        for _ in range(pages):
            writer.add_blank_page(72, 72)
        writer.write(pdf)
        return (pdf, self.root, name)

    async def test_long_document_and_short_files(self):
        active = set()
        groups = []
        books = []

        async def parse(source, directory, base, labels):
            active.add(base)
            groups.append(active.copy())
            if base == "long":
                books.append((len(labels), labels[0], labels[-1]))
            await asyncio.sleep(0)
            active.remove(base)

        self.parse.side_effect = parse
        jobs = [self.job("long", 3001)] + [self.job(str(i), 3) for i in range(4)]
        errors = await self.scheduler.extract(jobs)
        self.assertEqual(errors, [""] * 5)
        self.assertIn({"0", "1", "2", "3"}, groups)
        self.assertTrue(all(g == {"long"} for g in groups if "long" in g))
        self.assertEqual(books, [(3001, "1", "3001")])
        self.assertEqual(self.parse.await_count, 5)

    async def test_low_memory_does_not_start_inference(self):
        self.free.return_value = 12
        errors = await self.scheduler.extract([self.job("a", 1)])
        self.assertIn("Insufficient free GPU memory", errors[0])
        self.parse.assert_not_awaited()

    def test_normal_worker_uses_native_window(self):
        os.environ[backend.WINDOW_ENV] = "16"
        self.assertNotIn(backend.WINDOW_ENV, backend._mineru_environment(self.settings))

    async def test_custom_memory_thresholds_apply_to_each_group(self):
        scheduler = backend.Scheduler(
            Settings(self.root, self.root, cold_gib=7.5, warm_gib=2)
        )
        self.free.side_effect = [7.5, 2, 1.9]
        errors = await scheduler.extract([self.job(str(i), 18) for i in range(3)])
        self.assertEqual(errors[:2], ["", ""])
        self.assertIn("2 GiB required", errors[2])
        self.assertEqual(self.parse.await_count, 2)

    @patch.object(backend, "release_cache")
    async def test_retry_uses_custom_warm_limit(self, release):
        scheduler = backend.Scheduler(Settings(self.root, self.root, warm_gib=5))
        self.free.side_effect = [31, 4]
        self.parse.side_effect = RuntimeError("CUDA out of memory")
        errors = await scheduler.extract([self.job("large", 20)])
        self.assertIn("CUDA out of memory", errors[0])
        self.parse.assert_awaited_once()
        release.assert_called_once()

    @patch.object(backend, "release_cache")
    async def test_oom_retries_whole_book_once_then_restores_default(self, release):
        attempts = []

        async def parse(src, directory, base, labels):
            attempts.append((len(labels), os.environ.get(backend.WINDOW_ENV)))
            raise RuntimeError("CUDA out of memory")

        self.parse.side_effect = parse
        errors = await self.scheduler.extract([self.job("book", 130)])
        self.assertIn("CUDA out of memory", errors[0])
        self.assertEqual(attempts, [(130, None), (130, "8")])
        self.assertNotIn(backend.WINDOW_ENV, os.environ)
        release.assert_called_once()

    async def test_one_error_does_not_discard_siblings(self):
        self.parse.side_effect = [ValueError("broken"), None]
        errors = await self.scheduler.extract([self.job("a", 1), self.job("b", 1)])
        self.assertIn("broken", errors[0])
        self.assertEqual(errors[1], "")

    @patch.object(backend, "release_cache")
    async def test_concurrent_oom_does_not_repeat_successful_files(self, release):
        self.parse.side_effect = [None, RuntimeError("CUDA out of memory"), None]
        jobs = [self.job("a", 2), self.job("b", 2)]
        errors = await self.scheduler.extract(jobs)
        self.assertEqual(errors, ["", ""])
        self.assertEqual(
            [call.args[2] for call in self.parse.await_args_list], ["a", "b", "b"]
        )
        release.assert_called_once()

    async def test_rechecks_memory_before_next_book(self):
        self.free.side_effect = [31, 2]
        errors = await self.scheduler.extract([self.job("a", 65), self.job("b", 100)])
        self.assertEqual(errors[0], "")
        self.assertIn("Insufficient free GPU memory", errors[1])
        self.parse.assert_awaited_once()
