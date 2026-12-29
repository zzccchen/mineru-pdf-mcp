"""One local MinerU Standard invocation, without OCR post-processing."""

from __future__ import annotations

import asyncio
import gc
import os
import traceback
from pathlib import Path

from page_mapping import page_marker
from pdf_settings import Settings, load_settings

MAX_FILES = 4
SHORT_GROUP_PAGES = 16
WINDOW_ENV = "MINERU_PROCESSING_WINDOW_SIZE"


def _mineru_environment(settings: Settings | None = None) -> dict[str, str]:
    settings = settings or load_settings()
    env = os.environ.copy()
    # Use MinerU 4.3's native 64-page window for ordinary calls.
    env.pop(WINDOW_ENV, None)
    env.update(
        MINERU_DEVICE_MODE="cuda",
        MINERU_MODEL_BASE_DIR=str(settings.model_dir),
        MINERU_MODEL_SOURCE="local",
        MINERU_MODEL_SMALL_BACKEND="torch",
        MINERU_MODEL_VLM_ENGINE="lmdeploy",
        MINERU_MODEL_VLM_SERVER_URL="",
        HF_HUB_OFFLINE="1",
        USE_HUB_KERNELS="NO",
        PYTHONUTF8="1",
    )
    cuda = env.get("CUDA_PATH")
    if cuda:
        env["CUDA_HOME"] = cuda
        env["PATH"] = str(Path(cuda) / "bin") + os.pathsep + env.get("PATH", "")
    return env


def annotated_markdown(result, labels: list[str], asset_base: str = "") -> str:
    """Keep MinerU's full paginated view with source page markers."""
    if [page.page_idx for page in result.pages] != list(
        range(len(labels))
    ) or not labels:
        raise ValueError("MinerU page sequence differs from the source PDF")
    chunks = result.markdown(add_markers=True, asset_base_url=asset_base).split(
        "\n\n---\n\n"
    )
    if len(chunks) != len(labels):
        # A literal horizontal rule can also occur inside a PDF page.
        chunks = [
            type(result)(
                middle_json=result.middle_json.model_copy(update={"pages": [page]})
            ).markdown(add_markers=True, asset_base_url=asset_base)
            for page in result.pages
        ]
    return (
        "\n\n".join(
            page_marker(i, label or str(i)) + "\n\n" + chunk.strip()
            for i, (label, chunk) in enumerate(zip(labels, chunks, strict=True), 1)
        ).rstrip()
        + "\n"
    )


async def parse_document(
    source: Path, directory: Path, asset_base: str, labels: list[str]
) -> None:
    from docvortex.export import materialize_middle, validate_materialized_assets
    from mineru import ParseResult, parse_async
    from mineru.config import VlmConfig

    result = await parse_async(
        source,
        tier="standard",
        ocr_mode="auto",
        vlm_config=VlmConfig(engine="lmdeploy"),
    )
    middle, assets = materialize_middle(result.middle_json)
    validate_materialized_assets(middle, assets)
    markdown = annotated_markdown(ParseResult(middle_json=middle), labels, asset_base)
    asset_root = (directory / asset_base).resolve()
    if not asset_root.is_relative_to(directory.resolve()):
        raise ValueError("Invalid asset directory")
    for name, data in assets.items():
        target = (asset_root / name).resolve()
        if not target.is_relative_to(asset_root):
            raise ValueError(f"Invalid asset path: {name}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    (directory / "result.md").write_text(markdown, encoding="utf-8")


def free_memory():
    import torch

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is unavailable. Run scripts/doctor.ps1.")
    return torch.cuda.mem_get_info()[0] / 2**30


def release_cache():
    import torch

    gc.collect()
    torch.cuda.empty_cache()


class Scheduler:
    """Share the GPU across short files. MinerU owns all page windowing."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or load_settings()
        self.loaded = False

    async def parse(self, job):
        try:
            await parse_document(*job[1:])
            self.loaded = True
            return ""
        except Exception:
            return traceback.format_exc()

    async def extract(self, jobs):
        from pypdf import PdfReader

        errors = [""] * len(jobs)
        pending = []
        for i, (source, directory, base) in enumerate(jobs):
            try:
                with source.open("rb") as stream:
                    labels = PdfReader(stream).page_labels
                if not labels:
                    raise ValueError("Empty PDF")
                pending.append((i, source, directory, base, labels))
            except Exception:
                errors[i] = traceback.format_exc()

        pending.sort(key=lambda job: len(job[-1]))
        while pending:
            group = [pending.pop(0)]
            pages = len(group[0][-1])
            while (
                pending
                and pages + len(pending[0][-1]) <= SHORT_GROUP_PAGES
                and len(group) < MAX_FILES
            ):
                pages += len(pending[0][-1])
                group.append(pending.pop(0))
            required = self.settings.warm_gib if self.loaded else self.settings.cold_gib
            available = free_memory()
            if available < required:
                for job in group:
                    errors[job[0]] = (
                        f"Insufficient free GPU memory for MinerU: {available:.2f} GiB "
                        f"free, {required:g} GiB required. Release other GPU workloads."
                    )
                continue
            print(f"MinerU documents={len(group)} pages={pages}", flush=True)
            results = await asyncio.gather(*(self.parse(job) for job in group))
            for job, error in zip(group, results, strict=True):
                # No other parse is active while changing the process-wide setting.
                if "out of memory" in error.lower() and "cuda" in error.lower():
                    release_cache()
                    if free_memory() >= self.settings.warm_gib:
                        print(
                            "CUDA OOM: retrying one PDF alone with an 8-page window",
                            flush=True,
                        )
                        os.environ[WINDOW_ENV] = "8"
                        try:
                            error = await self.parse(job)
                        finally:
                            os.environ.pop(WINDOW_ENV, None)
                errors[job[0]] = error
        return errors
