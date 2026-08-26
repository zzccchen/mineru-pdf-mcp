from __future__ import annotations

import atexit
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time
from typing import IO, Any
from urllib.error import URLError
from urllib.request import urlopen

from mineru_backend import MINERU_ENV, PROJECT_ROOT, _mineru_environment


MINERU_PYTHON = MINERU_ENV / "Scripts" / "python.exe"
DEFAULT_IDLE_TIMEOUT_SECONDS = 300.0


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def _normalize_url(url: str) -> str:
    return url.rstrip("/")


def _health_payload(base_url: str, timeout_seconds: float = 1.0) -> dict[str, Any]:
    with urlopen(  # noqa: S310 - the URL is loopback or explicitly configured.
        f"{_normalize_url(base_url)}/health",
        timeout=timeout_seconds,
    ) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise RuntimeError("MinerU API returned an invalid health response.")
    return payload


def _tail(path: Path, limit: int = 8000) -> str:
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")[-limit:]


def _configured_idle_timeout_seconds() -> float:
    raw_value = os.environ.get(
        "PDF_MCP_MINERU_IDLE_TIMEOUT_SECONDS",
        str(int(DEFAULT_IDLE_TIMEOUT_SECONDS)),
    )
    try:
        timeout = float(raw_value)
    except ValueError as exc:
        raise ValueError(
            "PDF_MCP_MINERU_IDLE_TIMEOUT_SECONDS must be a non-negative number."
        ) from exc
    if timeout < 0:
        raise ValueError(
            "PDF_MCP_MINERU_IDLE_TIMEOUT_SECONDS must be a non-negative number."
        )
    return timeout


class MinerUServiceLease:
    """Keep a managed MinerU API alive until one conversion finishes."""

    def __init__(
        self,
        base_url: str,
        service: MinerUService | None,
    ) -> None:
        self.base_url = base_url
        self._service = service
        self._released = False
        self._lock = threading.Lock()

    def release(self) -> None:
        with self._lock:
            if self._released:
                return
            self._released = True
        if self._service is not None:
            self._service._release_managed_request()


class MinerUService:
    """Lazily own one preloaded MinerU API for the lifetime of the MCP server."""

    def __init__(
        self,
        startup_timeout_seconds: float = 120.0,
        idle_timeout_seconds: float | None = None,
    ) -> None:
        self.startup_timeout_seconds = startup_timeout_seconds
        self.idle_timeout_seconds = (
            _configured_idle_timeout_seconds()
            if idle_timeout_seconds is None
            else idle_timeout_seconds
        )
        if self.idle_timeout_seconds < 0:
            raise ValueError("idle_timeout_seconds must be non-negative.")
        self._lock = threading.Lock()
        self._process: subprocess.Popen[bytes] | None = None
        self._temporary: tempfile.TemporaryDirectory[str] | None = None
        self._stdout_file: IO[bytes] | None = None
        self._stderr_file: IO[bytes] | None = None
        self._stdout_path: Path | None = None
        self._stderr_path: Path | None = None
        self._base_url: str | None = None
        self._atexit_registered = False
        self._active_requests = 0
        self._idle_timer: threading.Timer | None = None

    def acquire(self) -> MinerUServiceLease:
        external_url = os.environ.get("PDF_MCP_MINERU_API_URL", "").strip()
        if external_url:
            base_url = _normalize_url(external_url)
            self._wait_until_healthy(base_url, process=None)
            return MinerUServiceLease(base_url, service=None)

        with self._lock:
            self._cancel_idle_timer_locked()
            if self._is_running():
                base_url = self._base_url
                assert base_url is not None
            else:
                self._stop_locked()
                base_url = self._start_locked()
            self._active_requests += 1
            return MinerUServiceLease(base_url, service=self)

    def _release_managed_request(self) -> None:
        with self._lock:
            if self._active_requests <= 0:
                return
            self._active_requests -= 1
            if self._active_requests == 0:
                self._schedule_idle_stop_locked()

    def stop(self) -> None:
        with self._lock:
            self._cancel_idle_timer_locked()
            self._stop_locked()
            self._active_requests = 0

    def _is_running(self) -> bool:
        process = self._process
        return (
            process is not None
            and self._base_url is not None
            and process.poll() is None
        )

    def _cancel_idle_timer_locked(self) -> None:
        timer = self._idle_timer
        self._idle_timer = None
        if timer is not None:
            timer.cancel()

    def _schedule_idle_stop_locked(self) -> None:
        self._cancel_idle_timer_locked()
        if self.idle_timeout_seconds == 0 or not self._is_running():
            return
        timer = threading.Timer(
            self.idle_timeout_seconds,
            self._stop_if_idle,
        )
        timer.daemon = True
        self._idle_timer = timer
        timer.start()

    def _stop_if_idle(self) -> None:
        with self._lock:
            self._idle_timer = None
            if self._active_requests == 0:
                self._stop_locked()

    def _start_locked(self) -> str:
        if not MINERU_PYTHON.is_file():
            raise FileNotFoundError(
                "MinerU Python runtime not found. Run scripts/setup-mineru.ps1 first."
            )

        temporary = tempfile.TemporaryDirectory(prefix="pdf-mcp-mineru-")
        temporary_root = Path(temporary.name)
        output_root = temporary_root / "output"
        output_root.mkdir()
        stdout_path = temporary_root / "mineru-api.stdout.log"
        stderr_path = temporary_root / "mineru-api.stderr.log"
        stdout_file = stdout_path.open("wb")
        stderr_file = stderr_path.open("wb")
        port = _find_free_port()
        base_url = f"http://127.0.0.1:{port}"

        env = _mineru_environment("gpu")
        env.update(
            {
                "MINERU_API_OUTPUT_ROOT": str(output_root),
                "MINERU_API_MAX_CONCURRENT_REQUESTS": "1",
                "MINERU_API_DISABLE_ACCESS_LOG": "1",
                "MINERU_API_ENABLE_FASTAPI_DOCS": "0",
            }
        )
        env.pop("MINERU_API_SHUTDOWN_ON_STDIN_EOF", None)
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        command = [
            str(MINERU_PYTHON),
            "-m",
            "mineru.cli.fast_api",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--enable-vlm-preload",
            "true",
        ]

        try:
            process = subprocess.Popen(
                command,
                cwd=str(PROJECT_ROOT),
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=stdout_file,
                stderr=stderr_file,
                creationflags=creationflags,
            )
        except Exception:
            stdout_file.close()
            stderr_file.close()
            temporary.cleanup()
            raise

        self._process = process
        self._temporary = temporary
        self._stdout_file = stdout_file
        self._stderr_file = stderr_file
        self._stdout_path = stdout_path
        self._stderr_path = stderr_path
        self._base_url = base_url
        if not self._atexit_registered:
            atexit.register(self.stop)
            self._atexit_registered = True

        try:
            self._wait_until_healthy(base_url, process)
        except Exception:
            details = (_tail(stderr_path) or _tail(stdout_path)).strip()
            self._stop_locked()
            suffix = f"\n{details}" if details else ""
            raise RuntimeError(f"MinerU API failed to start.{suffix}") from None
        return base_url

    def _wait_until_healthy(
        self,
        base_url: str,
        process: subprocess.Popen[bytes] | None,
    ) -> None:
        deadline = time.monotonic() + self.startup_timeout_seconds
        last_error = "health endpoint is not ready"
        while time.monotonic() < deadline:
            if process is not None and process.poll() is not None:
                raise RuntimeError(
                    f"MinerU API exited with code {process.returncode}."
                )
            try:
                health = _health_payload(base_url)
                if health.get("status") == "healthy":
                    return
                last_error = str(health.get("error", health.get("status", health)))
            except (OSError, URLError, ValueError, RuntimeError) as exc:
                last_error = str(exc)
            time.sleep(0.25)
        raise TimeoutError(
            f"MinerU API did not become healthy within "
            f"{self.startup_timeout_seconds:g} seconds: {last_error}"
        )

    def _stop_locked(self) -> None:
        self._cancel_idle_timer_locked()
        process = self._process
        self._process = None
        self._base_url = None
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)

        for stream in (self._stdout_file, self._stderr_file):
            if stream is not None:
                stream.close()
        self._stdout_file = None
        self._stderr_file = None
        self._stdout_path = None
        self._stderr_path = None

        temporary = self._temporary
        self._temporary = None
        if temporary is not None:
            try:
                temporary.cleanup()
            except OSError:
                pass
