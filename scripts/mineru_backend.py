"""One local MinerU Standard invocation, without OCR post-processing."""

from __future__ import annotations

import os
from pathlib import Path

from page_mapping import page_marker

MODEL_DIR = Path("E:/PDFData/models/mineru-4.3")


def _mineru_environment() -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        MINERU_DEVICE_MODE="cuda",
        MINERU_MODEL_BASE_DIR=str(MODEL_DIR),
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
    """Keep MinerU's full paginated view and source page markers."""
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


def extract(source: Path, directory: Path, asset_base: str) -> None:
    from docvortex.export import materialize_middle, validate_materialized_assets
    from mineru import ParseResult, parse
    from mineru.config import VlmConfig
    from pypdf import PdfReader

    with source.open("rb") as pdf:
        labels = PdfReader(pdf).page_labels
    result = parse(
        source,
        tier="standard",
        ocr_mode="auto",
        vlm_config=VlmConfig(engine="lmdeploy"),
    )
    middle, assets = materialize_middle(result.middle_json)
    validate_materialized_assets(middle, assets)
    markdown = annotated_markdown(ParseResult(middle_json=middle), labels, asset_base)
    for name, data in assets.items():
        target = (directory / asset_base / name).resolve()
        if not target.is_relative_to(directory):
            raise ValueError(f"Invalid asset path: {name}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    (directory / "result.md").write_text(markdown, encoding="utf-8")
