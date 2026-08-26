from __future__ import annotations

import json
import os
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Any

from conversion_artifacts import sync_referenced_images

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MINERU_ENV = PROJECT_ROOT / ".venv-mineru"
MINERU_EXE = MINERU_ENV / "Scripts" / "mineru.exe"
MINERU_PYTHON = MINERU_ENV / "Scripts" / "python.exe"
PAGE_EXPORTER = PROJECT_ROOT / "scripts" / "mineru_page_export.py"


def mineru_runtime_version() -> str:
    """Read the installed version without importing the heavyweight runtime."""
    site_packages = MINERU_ENV / "Lib" / "site-packages"
    candidates = sorted(site_packages.glob("mineru-*.dist-info"))
    if not candidates:
        return "not-installed"
    name = candidates[-1].name
    return name.removeprefix("mineru-").removesuffix(".dist-info")


def mineru_is_available() -> bool:
    return MINERU_EXE.is_file() and mineru_runtime_version() != "not-installed"


def _cuda_toolkit_path() -> Path | None:
    configured_value = os.environ.get("CUDA_PATH")
    configured = Path(configured_value) if configured_value else None
    if (
        configured is not None
        and configured.is_dir()
        and (configured / "bin").is_dir()
    ):
        return configured
    cuda_root = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / (
        "NVIDIA GPU Computing Toolkit/CUDA"
    )
    candidates = sorted(
        (path for path in cuda_root.glob("v*") if (path / "bin").is_dir()),
        key=lambda path: tuple(
            int(part) for part in path.name.removeprefix("v").split(".")
        ),
        reverse=True,
    )
    return candidates[0] if candidates else None


@lru_cache(maxsize=1)
def mineru_gpu_is_available() -> bool:
    """Probe the isolated runtime without importing it into the MCP process."""
    if (
        not mineru_is_available()
        or not MINERU_PYTHON.is_file()
        or _cuda_toolkit_path() is None
    ):
        return False
    statement = (
        "import importlib.util, torch; "
        "assert torch.cuda.is_available(); "
        "assert importlib.util.find_spec('lmdeploy') is not None"
    )
    try:
        completed = subprocess.run(
            [str(MINERU_PYTHON), "-c", statement],
            cwd=str(PROJECT_ROOT),
            env=os.environ.copy(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return completed.returncode == 0


def _mineru_environment(device: str = "gpu") -> dict[str, str]:
    """Build an isolated MinerU environment for CPU or CUDA inference."""
    if device not in {"cpu", "gpu"}:
        raise ValueError("MinerU device must be 'cpu' or 'gpu'.")
    env = os.environ.copy()
    env["MINERU_DEVICE_MODE"] = device
    env.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    if device == "cpu":
        env["CUDA_VISIBLE_DEVICES"] = ""
        return env

    configured = _cuda_toolkit_path()
    if configured is None:
        raise FileNotFoundError(
            "CUDA Toolkit not found. LMDeploy requires CUDA_PATH to point "
            "to an installed CUDA Toolkit."
        )

    env["CUDA_PATH"] = str(configured)
    env["CUDA_HOME"] = str(configured)
    env["PATH"] = os.pathsep.join(
        [str(configured / "bin"), env.get("PATH", "")]
    )
    return env


def _tail(path: Path, limit: int = 8000) -> str:
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")[-limit:]


def _find_markdown(work_dir: Path, stem: str) -> Path:
    exact = sorted(work_dir.rglob(f"{stem}.md"))
    candidates = exact or sorted(work_dir.rglob("*.md"))
    if len(candidates) != 1:
        relative = [str(path.relative_to(work_dir)) for path in candidates]
        raise RuntimeError(
            "MinerU did not produce exactly one Markdown result: "
            + json.dumps(relative, ensure_ascii=False)
        )
    return candidates[0]


def _find_middle_json(work_dir: Path, stem: str) -> Path:
    exact = sorted(work_dir.rglob(f"{stem}_middle.json"))
    candidates = exact or sorted(work_dir.rglob("*_middle.json"))
    if len(candidates) != 1:
        relative = [str(path.relative_to(work_dir)) for path in candidates]
        raise RuntimeError(
            "MinerU did not produce exactly one middle JSON result: "
            + json.dumps(relative, ensure_ascii=False)
        )
    return candidates[0]


def _export_page_markdown(
    input_pdf: Path,
    source_markdown: Path,
    middle_json: Path,
    device: str,
) -> dict[str, Any]:
    export_path = source_markdown.parent / f"{input_pdf.stem}_page_export.json"
    completed = subprocess.run(
        [
            str(MINERU_PYTHON),
            str(PAGE_EXPORTER),
            "--input-pdf",
            str(input_pdf),
            "--middle-json",
            str(middle_json),
            "--source-markdown",
            str(source_markdown),
            "--output-json",
            str(export_path),
        ],
        cwd=str(PROJECT_ROOT),
        env=_mineru_environment(device),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=120,
        check=False,
    )
    if completed.returncode != 0:
        details = completed.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(
            f"MinerU page export failed with exit code {completed.returncode}.\n"
            f"{details}"
        )
    result = json.loads(export_path.read_text(encoding="utf-8"))
    if not isinstance(result, dict):
        raise RuntimeError("MinerU page exporter returned an invalid result.")
    return result


def _mineru_command(
    input_pdf: Path,
    work_dir: Path,
    preserve_charts: bool,
    engine: str = "hybrid-engine",
    api_url: str | None = None,
) -> list[str]:
    command = [
        str(MINERU_EXE),
        "--path",
        str(input_pdf),
        "--output",
        str(work_dir),
        "--backend",
        engine,
    ]
    if engine == "hybrid-engine":
        command.extend(
            [
                "--effort",
                "medium",
                "--image-analysis",
                "false" if preserve_charts else "true",
            ]
        )
    elif engine != "pipeline":
        raise ValueError(f"Unsupported MinerU engine: {engine}")
    if api_url:
        command.extend(["--api-url", api_url.rstrip("/")])
    return command


def convert_with_mineru(
    input_pdf: Path,
    output_dir: Path,
    preserve_charts: bool,
    engine: str = "hybrid-engine",
    device: str = "gpu",
    timeout_seconds: int = 1800,
) -> dict[str, Any]:
    """Run the selected MinerU route and normalize its output artifacts."""
    if not mineru_is_available():
        raise FileNotFoundError(
            "MinerU runtime not found. Run scripts/setup-mineru.ps1 or use "
            "--backend paddle."
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    work_dir = output_dir / "mineru_work"
    stdout_path = output_dir / "mineru.stdout.log"
    stderr_path = output_dir / "mineru.stderr.log"
    command = _mineru_command(
        input_pdf=input_pdf,
        work_dir=work_dir,
        preserve_charts=preserve_charts,
        engine=engine,
        api_url=os.environ.get("MINERU_API_URL"),
    )

    with stdout_path.open("wb") as stdout_file, stderr_path.open("wb") as stderr_file:
        completed = subprocess.run(
            command,
            cwd=str(PROJECT_ROOT),
            env=_mineru_environment(device),
            stdin=subprocess.DEVNULL,
            stdout=stdout_file,
            stderr=stderr_file,
            timeout=timeout_seconds,
            check=False,
        )
    if completed.returncode != 0:
        details = (_tail(stderr_path) or _tail(stdout_path)).strip()
        raise RuntimeError(
            f"MinerU conversion failed with exit code {completed.returncode}.\n{details}"
        )

    source_markdown = _find_markdown(work_dir, input_pdf.stem)
    middle_json = _find_middle_json(work_dir, input_pdf.stem)
    page_export = _export_page_markdown(
        input_pdf, source_markdown, middle_json, device
    )
    markdown = str(page_export.get("markdown", ""))
    if not markdown.strip():
        raise RuntimeError("MinerU produced an empty Markdown document.")
    page_count = page_export.get("page_count")
    if (
        not isinstance(page_count, int)
        or isinstance(page_count, bool)
        or page_count < 1
    ):
        raise RuntimeError("MinerU page exporter returned an invalid page count.")

    markdown_path = output_dir / f"{input_pdf.stem}.md"
    markdown_path.write_text(markdown, encoding="utf-8")
    image_count = sync_referenced_images(
        markdown=markdown,
        source_root=source_markdown.parent,
        output_root=output_dir,
    )
    return {
        "input": str(input_pdf),
        "markdown": str(markdown_path),
        "characters": len(markdown),
        "images": image_count,
        "preserve_charts": preserve_charts,
        "backend": "mineru",
        "runtime_device": device,
        "runtime_engine": engine,
        "backend_version": mineru_runtime_version(),
        "mineru_artifacts": str(source_markdown.parent),
        "mineru_stdout": str(stdout_path),
        "mineru_stderr": str(stderr_path),
        "page_count": page_count,
    }
