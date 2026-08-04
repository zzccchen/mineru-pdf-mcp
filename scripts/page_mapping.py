from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any


PAGE_MAP_SCHEMA_VERSION = 1


def page_marker(pdf_page: int, page_label: str) -> str:
    """Build a rendering-neutral Markdown comment for one PDF page."""
    safe_label = html.escape(page_label, quote=True).replace("--", "-&#45;")
    return f"<!-- pdf-page: {pdf_page}; page-label: {safe_label} -->"


def build_page_map(
    input_pdf: Path,
    pages: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "schema": PAGE_MAP_SCHEMA_VERSION,
        "source_pdf": str(input_pdf),
        "page_count": len(pages),
        "pages": pages,
    }


def page_map_matches_markdown(markdown_path: Path, page_map_path: Path) -> bool:
    """Validate the map and the ordered page markers used by cache hits."""
    if not markdown_path.is_file() or not page_map_path.is_file():
        return False
    try:
        markdown = markdown_path.read_text(encoding="utf-8")
        page_map = json.loads(page_map_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    if not isinstance(page_map, dict):
        return False
    pages = page_map.get("pages")
    if (
        page_map.get("schema") != PAGE_MAP_SCHEMA_VERSION
        or not isinstance(pages, list)
        or page_map.get("page_count") != len(pages)
    ):
        return False

    previous_position = -1
    for expected_page, page in enumerate(pages, start=1):
        if not isinstance(page, dict):
            return False
        pdf_page = page.get("pdf_page")
        page_label = page.get("page_label")
        marker = page.get("marker")
        if (
            pdf_page != expected_page
            or not isinstance(page_label, str)
            or marker != page_marker(pdf_page, page_label)
            or markdown.count(marker) != 1
        ):
            return False
        position = markdown.find(marker)
        if position <= previous_position:
            return False
        previous_position = position
    return True
