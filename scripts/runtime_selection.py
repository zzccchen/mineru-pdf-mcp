from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from mineru_backend import mineru_gpu_is_available, mineru_is_available

DEVICE_ENV = "PDF_MCP_DEVICE"
VALID_DEVICES = {"auto", "cpu", "gpu"}
VALID_BACKENDS = {"auto", "mineru", "paddle"}


@dataclass(frozen=True)
class RuntimeSelection:
    """One fully resolved local inference route."""

    backend: str
    device: str
    engine: str

    @property
    def cache_identity(self) -> str:
        return f"{self.backend}:{self.engine}:{self.device}"

    @property
    def paddle_device(self) -> str:
        return "gpu:0" if self.device == "gpu" else "cpu"

    @property
    def uses_reusable_mineru_service(self) -> bool:
        return self.backend == "mineru" and self.engine == "hybrid-engine"


def normalize_device(requested: str | None) -> str:
    value = (requested or os.environ.get(DEVICE_ENV, "auto")).strip().lower()
    if value not in VALID_DEVICES:
        choices = ", ".join(sorted(VALID_DEVICES))
        raise ValueError(f"{DEVICE_ENV} must be one of: {choices}.")
    return value


def _paddle_probe_environment() -> dict[str, str]:
    env = os.environ.copy()
    site_packages = Path(sys.prefix) / "Lib" / "site-packages"
    dll_directories = [
        site_packages / "nvidia" / "cudnn" / "bin",
        site_packages / "nvidia" / "cublas" / "bin",
    ]
    existing = [str(path) for path in dll_directories if path.is_dir()]
    if existing:
        env["PATH"] = os.pathsep.join([*existing, env.get("PATH", "")])
    return env


def _run_paddle_probe(statement: str) -> bool:
    try:
        completed = subprocess.run(
            [sys.executable, "-c", statement],
            cwd=str(Path(__file__).resolve().parents[1]),
            env=_paddle_probe_environment(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return completed.returncode == 0


@lru_cache(maxsize=1)
def paddle_is_available() -> bool:
    if importlib.util.find_spec("paddle") is None:
        return False
    if importlib.util.find_spec("paddleocr_mcp") is None:
        return False
    return _run_paddle_probe("import paddle, paddleocr_mcp")


@lru_cache(maxsize=1)
def paddle_gpu_is_available() -> bool:
    if not paddle_is_available():
        return False
    return _run_paddle_probe(
        "import paddle; "
        "assert paddle.is_compiled_with_cuda(); "
        "assert paddle.device.cuda.device_count() > 0"
    )


def _mineru_selection(device: str) -> RuntimeSelection:
    if not mineru_is_available():
        raise FileNotFoundError(
            "MinerU runtime is unavailable. Run scripts/setup.ps1 first."
        )
    if device == "cpu":
        return RuntimeSelection("mineru", "cpu", "pipeline")
    if device == "gpu":
        if not mineru_gpu_is_available():
            raise RuntimeError(
                "GPU mode was requested, but the MinerU CUDA runtime is unavailable. "
                "Use PDF_MCP_DEVICE=cpu or rerun scripts/setup.ps1 -Device gpu."
            )
        return RuntimeSelection("mineru", "gpu", "hybrid-engine")
    gpu_available = mineru_gpu_is_available()
    return RuntimeSelection(
        "mineru",
        "gpu" if gpu_available else "cpu",
        "hybrid-engine" if gpu_available else "pipeline",
    )


def _paddle_selection(device: str) -> RuntimeSelection:
    if not paddle_is_available():
        raise FileNotFoundError(
            "The local PaddleOCR runtime is unavailable. Run scripts/setup.ps1 "
            "on a GPU device, or use the MinerU backend."
        )
    if device == "gpu" and not paddle_gpu_is_available():
        raise RuntimeError(
            "GPU mode was requested, but PaddlePaddle cannot access a CUDA device."
        )
    resolved_device = (
        "gpu"
        if device == "gpu" or (device == "auto" and paddle_gpu_is_available())
        else "cpu"
    )
    return RuntimeSelection("paddle", resolved_device, "paddleocr-vl")


def resolve_runtime(
    requested_backend: str,
    requested_device: str | None = None,
) -> RuntimeSelection:
    backend = requested_backend.strip().lower()
    if backend not in VALID_BACKENDS:
        choices = ", ".join(sorted(VALID_BACKENDS))
        raise ValueError(f"PDF_MCP_BACKEND must be one of: {choices}.")
    device = normalize_device(requested_device)

    if backend == "mineru":
        return _mineru_selection(device)
    if backend == "paddle":
        return _paddle_selection(device)

    if mineru_is_available():
        return _mineru_selection(device)
    return _paddle_selection(device)
