from __future__ import annotations

import os
import sys
from pathlib import Path

_DLL_DIRECTORY_HANDLES: list[object] = []


def configure_nvidia_dll_directories() -> None:
    site_packages = Path(sys.prefix) / "Lib" / "site-packages"
    dll_directories = [
        site_packages / "nvidia" / "cudnn" / "bin",
        site_packages / "nvidia" / "cublas" / "bin",
    ]
    missing = [str(path) for path in dll_directories if not path.is_dir()]
    if missing:
        raise FileNotFoundError(f"Missing NVIDIA DLL directories: {missing}")

    os.environ["PATH"] = os.pathsep.join(
        [*(str(path) for path in dll_directories), os.environ.get("PATH", "")]
    )
    if hasattr(os, "add_dll_directory"):
        _DLL_DIRECTORY_HANDLES.extend(
            os.add_dll_directory(str(path)) for path in dll_directories
        )


def main() -> None:
    device = os.environ.get("PADDLEOCR_MCP_DEVICE", "gpu:0")
    if device.startswith("gpu"):
        configure_nvidia_dll_directories()
    os.environ.setdefault("PADDLEOCR_MCP_MODEL", "PaddleOCR-VL-1.6")
    os.environ.setdefault("PADDLEOCR_MCP_PPOCR_SOURCE", "local")
    os.environ.setdefault("PADDLEOCR_MCP_DEVICE", device)
    os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")

    from paddleocr_mcp.__main__ import main as paddleocr_mcp_main

    paddleocr_mcp_main()


if __name__ == "__main__":
    main()
