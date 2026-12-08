"""Install official weights on request, then verify offline readiness."""

import argparse
from importlib.metadata import version
import os
from pathlib import Path
import subprocess
import sys

from mineru_backend import _mineru_environment, MODEL_DIR


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    os.environ.update(_mineru_environment())
    kit = Path(sys.executable).with_name("mineru-kit.exe")
    if args.download:
        env = os.environ.copy()
        for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "HF_HUB_OFFLINE"):
            env.pop(key, None)
        env.update(
            NO_PROXY="*",
            HF_HUB_DISABLE_XET="1",
            HF_HUB_DOWNLOAD_TIMEOUT="120",
            MINERU_MODEL_SOURCE="huggingface",
        )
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
                "huggingface",
            ],
            env=env,
            check=True,
        )

    import torch
    from mineru.config import get_config
    from mineru.model.download import verify_model_repo
    from mineru.model.registry import model_repos_for_tier

    for name, expected in (("mineru", "4.3.0"), ("lmdeploy", "0.18.0")):
        if version(name) != expected:
            raise RuntimeError(f"Expected {name} {expected}, found {version(name)}")
        print(name, expected)
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is unavailable")
    print(torch.__version__, torch.cuda.get_device_name(0))
    config = get_config().model
    if (
        Path(config.base_dir) != MODEL_DIR
        or config.source != "local"
        or config.small_backend != "torch"
        or config.vlm.engine != "lmdeploy"
        or config.vlm.server_url
    ):
        raise RuntimeError("Expected offline Torch + LMDeploy configuration")
    for repo in model_repos_for_tier("standard"):
        status = verify_model_repo(repo)
        if not status.ready:
            raise RuntimeError(f"Run setup.ps1 to install {repo.name}: {status}")
        print("ready", status.root)


if __name__ == "__main__":
    main()
