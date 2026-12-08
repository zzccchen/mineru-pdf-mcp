"""Serialize GPU requests across CLI and MCP clients using a local Windows pipe."""

from __future__ import annotations

import json
from multiprocessing.connection import Client, Listener
import os
from pathlib import Path
import secrets
import subprocess
from threading import Event, Timer
import time
import traceback

from filelock import FileLock
from mineru_backend import _mineru_environment, extract

ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / ".venv-standard/Scripts/python.exe"
STATE = ROOT / "output/standard-worker.json"
LOCK = ROOT / "output/standard.lock"
LOG = ROOT / "output/standard-worker.log"
TIMEOUT = 1740


def connect():
    data = json.loads(STATE.read_text("utf-8"))
    return Client(data["pipe"], family="AF_PIPE", authkey=bytes.fromhex(data["key"]))


def start():
    if not PYTHON.is_file():
        raise RuntimeError("MinerU Standard is missing. Run scripts/setup.ps1.")
    with LOG.open("wb") as stream:
        proc = subprocess.Popen(
            [str(PYTHON), str(Path(__file__).resolve())],
            cwd=ROOT,
            env=_mineru_environment(),
            stdin=subprocess.DEVNULL,
            stdout=stream,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    deadline = time.monotonic() + 20
    while not STATE.exists():
        if proc.poll() is not None or time.monotonic() >= deadline:
            if proc.poll() is None:
                proc.kill()
            raise RuntimeError(f"MinerU worker startup failed. See {LOG}")
        time.sleep(0.05)
    return connect()


def run_worker(source: Path, stage: Path, asset_base: str, log: Path) -> None:
    idle = int(os.environ.get("PDF_MCP_IDLE_SECONDS", "300"))
    if not 0 <= idle <= 86400:
        raise ValueError("PDF_MCP_IDLE_SECONDS must be between 0 and 86400")
    STATE.parent.mkdir(exist_ok=True)
    with FileLock(str(LOCK), timeout=1800):
        try:
            conn = connect()
        except (FileNotFoundError, ConnectionError):
            STATE.unlink(missing_ok=True)
            conn = start()
        try:
            with conn:
                conn.send_bytes(
                    json.dumps([str(source), str(stage), asset_base, idle]).encode()
                )
                if not conn.poll(TIMEOUT + 5):
                    raise TimeoutError(f"MinerU timed out. See {LOG}")
                error = conn.recv_bytes().decode()
        except (EOFError, ConnectionError) as exc:
            raise RuntimeError(f"MinerU worker stopped. See {LOG}") from exc
        if error:
            log.write_text(error, "utf-8")
            raise RuntimeError(f"MinerU conversion failed. See {log}")


def stop_worker(cancelled: Event | None = None) -> None:
    """Ask an idle worker to exit. Never interrupt an active conversion."""
    STATE.parent.mkdir(exist_ok=True)
    with FileLock(str(LOCK), timeout=1800):
        if STATE.exists() and not (cancelled and cancelled.is_set()):
            try:
                with connect() as conn:
                    conn.send_bytes(b"")
                    conn.recv_bytes()
            except (FileNotFoundError, ConnectionError, EOFError):
                STATE.unlink(missing_ok=True)


def serve() -> None:
    key = secrets.token_bytes(32)
    with Listener(family="AF_PIPE", authkey=key) as listener:
        info = dict(pipe=listener.address, key=key.hex(), pid=os.getpid())
        temp = STATE.with_suffix(".tmp")
        temp.write_text(json.dumps(info), "utf-8")
        temp.replace(STATE)
        idle = 30
        while True:
            # The stop request uses the client lock. If a client has already
            # started a job, cancelling this timer must also cancel a queued stop.
            cancelled = Event()
            alarm = Timer(idle, stop_worker, args=(cancelled,))
            alarm.daemon = True
            alarm.start()
            with listener.accept() as conn:
                cancelled.set()
                alarm.cancel()
                request = conn.recv_bytes(1024 * 1024)
                if not request:
                    STATE.unlink(missing_ok=True)
                    conn.send_bytes(b"")
                    return
                source, stage, asset_base, idle = json.loads(request)
                watchdog = Timer(TIMEOUT, os._exit, args=(124,))
                watchdog.daemon = True
                watchdog.start()
                try:
                    extract(Path(source), Path(stage), asset_base)
                    error = ""
                except Exception:
                    error = traceback.format_exc()
                finally:
                    watchdog.cancel()
                if not idle or error:
                    STATE.unlink(missing_ok=True)
                conn.send_bytes(error.encode())
                if not idle or error:
                    return


if __name__ == "__main__":
    serve()
