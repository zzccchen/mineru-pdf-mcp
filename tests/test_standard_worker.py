"""Exercise the real Windows pipe with a stub parser and no CUDA allocation."""

import os
from pathlib import Path
import sys
import tempfile
from threading import Thread
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import standard_worker as worker


@unittest.skipUnless(sys.platform == "win32", "Windows named pipe")
class WorkerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.enterContext(
            patch.multiple(
                worker, STATE=self.root / "worker.json", LOCK=self.root / "worker.lock"
            )
        )
        self.extract = self.enterContext(
            patch.object(worker.Scheduler, "extract", return_value=[""])
        )
        self.enterContext(patch.dict(os.environ, {"PDF_MCP_IDLE_SECONDS": "1"}))
        self.thread = Thread(target=worker.serve, daemon=True)
        self.thread.start()
        self.addCleanup(self.close)
        deadline = time.monotonic() + 5
        while not worker.STATE.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertTrue(worker.STATE.exists())

    def close(self):
        worker.stop_worker()
        self.thread.join(3)
        self.assertFalse(self.thread.is_alive())

    def request(self):
        worker.run_worker(
            self.root / "输入.pdf", self.root, "assets", self.root / "error.log"
        )

    def test_reuse_and_expiry_after_last_request(self):
        self.request()
        time.sleep(0.6)
        self.request()
        time.sleep(0.6)
        self.assertTrue(worker.STATE.exists())
        self.assertEqual(self.extract.call_count, 2)
        self.thread.join(3)
        self.assertFalse(worker.STATE.exists())

    def test_manual_release(self):
        self.request()
        worker.stop_worker()
        self.assertFalse(worker.STATE.exists())

    def test_no_idle_timeout_during_inference(self):
        self.request()
        self.extract.side_effect = lambda *args: time.sleep(1.15) or [""]
        self.request()
        self.assertTrue(worker.STATE.exists())

    def test_failure_retires_worker(self):
        self.extract.side_effect = ValueError("invalid PDF")
        with self.assertRaises(RuntimeError):
            self.request()
        self.assertIn("invalid PDF", (self.root / "error.log").read_text("utf8"))
        self.assertFalse(worker.STATE.exists())

    def test_batch_individual_errors(self):
        async def process(jobs):
            return ["", "bad PDF"]

        self.extract.side_effect = process
        jobs = [(self.root / f"{n}.pdf", self.root, "assets") for n in range(2)]
        self.assertEqual(worker.run_group(jobs), ["", "bad PDF"])
        self.assertFalse(worker.STATE.exists())
