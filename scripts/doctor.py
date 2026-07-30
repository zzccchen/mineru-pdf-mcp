from __future__ import annotations

import importlib.metadata
import ctypes
import os
from pathlib import Path
import platform
import sys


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


def package_version(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return "not installed"


def main() -> None:
    configure_nvidia_dll_directories()
    ctypes.WinDLL("cudnn64_9.dll")

    import paddle

    print(f"Python: {sys.version.split()[0]} ({platform.architecture()[0]})")
    print(f"paddlepaddle-gpu: {package_version('paddlepaddle-gpu')}")
    print(f"paddleocr: {package_version('paddleocr')}")
    print(f"paddleocr-mcp: {package_version('paddleocr-mcp')}")
    print(f"Paddle compiled with CUDA: {paddle.is_compiled_with_cuda()}")
    print(f"Paddle device: {paddle.device.get_device()}")

    if not paddle.is_compiled_with_cuda():
        raise RuntimeError("PaddlePaddle is not compiled with CUDA support.")
    if not paddle.device.get_device().startswith("gpu"):
        raise RuntimeError("PaddlePaddle did not select a GPU device.")


if __name__ == "__main__":
    main()

