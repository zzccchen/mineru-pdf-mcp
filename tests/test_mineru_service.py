from __future__ import annotations

import os
from pathlib import Path
import sys
import threading
import time
import unittest
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from mineru_service import (  # noqa: E402
    MinerUService,
    _configured_idle_timeout_seconds,
)


class FakeProcess:
    def __init__(self) -> None:
        self.returncode: int | None = None
        self.terminated = threading.Event()

    def poll(self) -> int | None:
        return self.returncode

    def terminate(self) -> None:
        self.returncode = 0
        self.terminated.set()

    def wait(self, timeout: float | None = None) -> int:
        return self.returncode or 0

    def kill(self) -> None:
        self.terminate()


def attach_running_process(service: MinerUService) -> FakeProcess:
    process = FakeProcess()
    service._process = process  # type: ignore[assignment]
    service._base_url = "http://127.0.0.1:8765"
    return process


class MinerUIdleShutdownTests(unittest.TestCase):
    @patch.dict(os.environ, {}, clear=False)
    def test_active_request_prevents_idle_shutdown(self) -> None:
        os.environ.pop("PDF_MCP_MINERU_API_URL", None)
        service = MinerUService(idle_timeout_seconds=0.05)
        process = attach_running_process(service)

        first = service.acquire()
        second = service.acquire()
        first.release()
        time.sleep(0.08)
        self.assertFalse(process.terminated.is_set())

        second.release()
        self.assertTrue(process.terminated.wait(0.5))

    @patch.dict(os.environ, {}, clear=False)
    def test_zero_timeout_keeps_model_until_explicit_stop(self) -> None:
        os.environ.pop("PDF_MCP_MINERU_API_URL", None)
        service = MinerUService(idle_timeout_seconds=0)
        process = attach_running_process(service)

        service.acquire().release()
        time.sleep(0.08)
        self.assertFalse(process.terminated.is_set())

        service.stop()
        self.assertTrue(process.terminated.is_set())

    @patch.dict(os.environ, {}, clear=False)
    def test_dead_service_restart_preserves_other_active_lease(self) -> None:
        os.environ.pop("PDF_MCP_MINERU_API_URL", None)
        service = MinerUService(idle_timeout_seconds=0.05)
        failed_process = attach_running_process(service)
        first = service.acquire()
        failed_process.returncode = 1
        replacement = FakeProcess()

        def restart() -> str:
            service._process = replacement  # type: ignore[assignment]
            service._base_url = "http://127.0.0.1:8766"
            return service._base_url

        with patch.object(service, "_start_locked", side_effect=restart):
            second = service.acquire()

        first.release()
        time.sleep(0.08)
        self.assertFalse(replacement.terminated.is_set())

        second.release()
        self.assertTrue(replacement.terminated.wait(0.5))

    @patch.dict(
        os.environ,
        {"PDF_MCP_MINERU_API_URL": "http://127.0.0.1:9000/"},
    )
    @patch("mineru_service.MinerUService._wait_until_healthy")
    def test_external_api_is_never_owned(
        self, wait_until_healthy: object
    ) -> None:
        service = MinerUService(idle_timeout_seconds=0.01)

        lease = service.acquire()
        lease.release()
        time.sleep(0.03)

        self.assertEqual(lease.base_url, "http://127.0.0.1:9000")
        self.assertIsNone(service._process)

    @patch.dict(
        os.environ,
        {"PDF_MCP_MINERU_IDLE_TIMEOUT_SECONDS": "invalid"},
    )
    def test_invalid_timeout_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "non-negative number"):
            _configured_idle_timeout_seconds()


if __name__ == "__main__":
    unittest.main()
