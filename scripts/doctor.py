"""Install official weights on request, then verify offline readiness."""

import argparse
from importlib.metadata import version
import os
from pathlib import Path
import subprocess
import sys

from mineru_backend import _mineru_environment
from pdf_settings import Settings, load_settings


def download_models(settings: Settings, *, direct: bool = False) -> None:
    """Network access is confined to the installer's model download process."""
    kit = Path(sys.executable).with_name("mineru-kit.exe")
    env = _mineru_environment(settings)
    env.pop("HF_HUB_OFFLINE", None)
    if direct:
        for key in list(env):
            if key.upper() in {"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"}:
                del env[key]
        env["NO_PROXY"] = "*"
    env.setdefault("HF_HUB_DISABLE_XET", "1")
    env.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "120")
    env["MINERU_MODEL_SOURCE"] = settings.model_source
    subprocess.run(
        [
            str(kit),
            "models",
            "download",
            "--tier",
            "standard",
            "--small-backend",
            "torch",
            "--vlm-engine",
            "lmdeploy",
            "--source",
            settings.model_source,
        ],
        env=env,
        check=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--direct-download", action="store_true")
    args = parser.parse_args()
    if args.direct_download and not args.download:
        parser.error("--direct-download requires --download")
    settings = load_settings()
    os.environ.update(_mineru_environment(settings))
    print("Model directory:", settings.model_dir)
    print("Default output:", settings.output_dir)
    print(
        f"Free VRAM thresholds: cold {settings.cold_gib:g} GiB, warm {settings.warm_gib:g} GiB"
    )
    print("Idle timeout (seconds):", settings.idle_seconds)

    import torch
    from mineru.config import get_config
    from mineru.model.download import verify_model_repo
    from mineru.model.registry import model_repos_for_tier

    for name, expected in (("mineru", "4.3.0"), ("lmdeploy", "0.18.0")):
        if version(name) != expected:
            raise RuntimeError(f"Expected {name} {expected}, found {version(name)}")
        print(name, expected)
    if not torch.cuda.is_available():
        raise RuntimeError(
            "CUDA is unavailable. This runtime requires an NVIDIA GPU and "
            "a driver compatible with the locked CUDA 12.8 build of PyTorch."
        )
    print(torch.__version__, torch.cuda.get_device_name(0))
    config = get_config().model
    if (
        Path(config.base_dir) != settings.model_dir
        or config.source != "local"
        or config.small_backend != "torch"
        or config.vlm.engine != "lmdeploy"
        or config.vlm.server_url
    ):
        raise RuntimeError("Expected offline Torch + LMDeploy configuration")
    if args.download:
        download_models(settings, direct=args.direct_download)
    for repo in model_repos_for_tier("standard"):
        status = verify_model_repo(repo)
        if not status.ready:
            raise RuntimeError(f"Run setup.ps1 to install {repo.name}: {status}")
        print("ready", status.root)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"MinerU check failed: {exc}") from exc
