from __future__ import annotations

import importlib.metadata
import platform
import sys

from mineru_backend import (
    mineru_gpu_is_available,
    mineru_is_available,
    mineru_runtime_version,
)
from runtime_selection import (
    paddle_gpu_is_available,
    paddle_is_available,
    resolve_runtime,
)


def package_version(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return "not installed"


def main() -> None:
    selection = resolve_runtime("auto", "auto")
    print(f"Python: {sys.version.split()[0]} ({platform.architecture()[0]})")
    if mineru_is_available():
        print(
            f"MinerU: {mineru_runtime_version()} "
            f"(CUDA available: {mineru_gpu_is_available()})"
        )
    else:
        print("MinerU: not installed")
    if paddle_is_available():
        print(
            f"PaddleOCR MCP: {package_version('paddleocr-mcp')} "
            f"(CUDA available: {paddle_gpu_is_available()})"
        )
    else:
        print("PaddleOCR MCP: not installed (optional GPU fallback)")
    print(
        "Selected runtime: "
        f"backend={selection.backend}, engine={selection.engine}, "
        f"device={selection.device}"
    )


if __name__ == "__main__":
    main()
