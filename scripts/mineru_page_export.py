from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Callable

from page_mapping import build_page_map, page_marker


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export MinerU Markdown with stable PDF page markers."
    )
    parser.add_argument("--input-pdf", required=True, type=Path)
    parser.add_argument("--middle-json", required=True, type=Path)
    parser.add_argument("--source-markdown", required=True, type=Path)
    parser.add_argument("--output-json", required=True, type=Path)
    return parser.parse_args()


def _select_renderer(backend: str) -> Callable[[list, str, str], Any]:
    if backend == "pipeline":
        from mineru.backend.pipeline.pipeline_middle_json_mkcontent import union_make

        return union_make
    if backend in {"hybrid", "vlm"}:
        from mineru.backend.vlm.vlm_middle_json_mkcontent import union_make

        return union_make
    if backend == "office":
        from mineru.backend.office.office_middle_json_mkcontent import union_make

        return union_make
    raise ValueError(f"Unsupported MinerU middle-json backend: {backend}")


def _page_labels(input_pdf: Path, page_count: int) -> list[str]:
    from pypdf import PdfReader

    try:
        labels = list(PdfReader(str(input_pdf)).page_labels)
    except Exception:
        labels = []
    return [
        str(labels[index]).strip()
        if index < len(labels) and str(labels[index]).strip()
        else str(index + 1)
        for index in range(page_count)
    ]


def main() -> None:
    from mineru.utils.enum_class import MakeMode

    args = parse_args()
    middle = json.loads(args.middle_json.read_text(encoding="utf-8"))
    pdf_info = middle.get("pdf_info")
    if not isinstance(pdf_info, list):
        raise ValueError("MinerU middle JSON does not contain a page list.")
    render = _select_renderer(str(middle.get("_backend", "")))
    labels = _page_labels(args.input_pdf, len(pdf_info))

    page_chunks: list[str] = []
    annotated_sections: list[str] = []
    pages: list[dict[str, Any]] = []
    for ordinal, page_info in enumerate(pdf_info):
        if not isinstance(page_info, dict):
            raise ValueError(f"Invalid MinerU page entry at index {ordinal}.")
        page_idx = int(page_info.get("page_idx", ordinal))
        pdf_page = page_idx + 1
        page_label = labels[page_idx] if page_idx < len(labels) else str(pdf_page)
        marker = page_marker(pdf_page, page_label)
        chunk = str(render([page_info], MakeMode.MM_MD, "images") or "").strip()
        if chunk:
            page_chunks.append(chunk)
        annotated_sections.append(marker + (f"\n\n{chunk}" if chunk else ""))
        pages.append(
            {
                "pdf_page": pdf_page,
                "page_label": page_label,
                "marker": marker,
                "has_content": bool(chunk),
            }
        )

    original = args.source_markdown.read_text(encoding="utf-8").strip()
    rebuilt = "\n\n".join(page_chunks).strip()
    if rebuilt != original:
        raise RuntimeError(
            "Per-page MinerU Markdown does not match the aggregate Markdown."
        )

    result = {
        "markdown": "\n\n".join(annotated_sections).strip() + "\n",
        "page_map": build_page_map(args.input_pdf.resolve(), pages),
    }
    args.output_json.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
