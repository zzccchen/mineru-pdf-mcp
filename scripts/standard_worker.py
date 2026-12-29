"""Serialize GPU requests across CLI and MCP clients using a local Windows pipe."""

from __future__ import annotations

import asyncio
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
from mineru_backend import _mineru_environment, Scheduler, MAX_FILES

ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / ".venv-standard/Scripts/python.exe"
STATE = ROOT / "output/standard-worker.json"
LOCK = ROOT / "output/standard.lock"
LOG = ROOT / "output/standard-worker.log"
CALL_TIMEOUT = 86400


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
    error = run_group([(source, stage, asset_base)])[0]
    if error:
        log.write_text(error, "utf-8")
        raise RuntimeError(f"MinerU conversion failed. See {log}")


def run_group(jobs):
    idle = int(os.environ.get("PDF_MCP_IDLE_SECONDS", "300"))
    if not 0 <= idle <= 86400:
        raise ValueError("PDF_MCP_IDLE_SECONDS must be between 0 and 86400")
    STATE.parent.mkdir(exist_ok=True)
    with FileLock(str(LOCK), timeout=CALL_TIMEOUT):
        try:
            conn = connect()
        except (FileNotFoundError, ConnectionError):
            STATE.unlink(missing_ok=True)
            conn = start()
        try:
            with conn:
                conn.send_bytes(json.dumps([jobs, idle], default=str).encode())
                if not conn.poll(CALL_TIMEOUT + 10):
                    raise TimeoutError(f"MinerU timed out. See {LOG}")
                return json.loads(conn.recv_bytes())
        except (EOFError, ConnectionError) as exc:
            raise RuntimeError(f"MinerU worker stopped. See {LOG}") from exc


def stop_worker(cancelled: Event | None = None) -> None:
    """Ask an idle worker to exit. Never interrupt an active conversion."""
    STATE.parent.mkdir(exist_ok=True)
    with FileLock(str(LOCK), timeout=CALL_TIMEOUT):
        if STATE.exists() and not (cancelled and cancelled.is_set()):
            try:
                with connect() as conn:
                    conn.send_bytes(b"")
                    conn.recv_bytes()
            except (FileNotFoundError, ConnectionError, EOFError):
                STATE.unlink(missing_ok=True)


def serve() -> None:
    key = secrets.token_bytes(32)
    scheduler = Scheduler()
    with (
        asyncio.Runner() as runner,
        Listener(family="AF_PIPE", authkey=key) as listener,
    ):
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
                data = json.loads(request)
                legacy = len(data) == 4
                jobs, idle = ([data[:3]], data[3]) if legacy else data
                if not 1 <= len(jobs) <= MAX_FILES:
                    raise ValueError("Invalid job count")
                watchdog = Timer(CALL_TIMEOUT, os._exit, args=(124,))
                watchdog.daemon = True
                watchdog.start()
                try:
                    inputs = [
                        (Path(src), Path(stage), base) for src, stage, base in jobs
                    ]
                    errors = runner.run(scheduler.extract(inputs))
                except Exception:
                    errors = [traceback.format_exc()] * len(jobs)
                finally:
                    watchdog.cancel()
                retire = not idle or any(errors)
                if retire:
                    STATE.unlink(missing_ok=True)
                conn.send_bytes((errors[0] if legacy else json.dumps(errors)).encode())
                if retire:
                    return


if __name__ == "__main__":
    serve()
