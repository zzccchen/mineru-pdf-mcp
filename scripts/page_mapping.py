from __future__ import annotations

import html
from pathlib import Path
import re


PAGE_MARKER_PREFIX = "<!-- pdf-page:"
PAGE_MARKER_PATTERN = re.compile(
    r"^<!-- pdf-page: ([1-9]\d*); page-label: (.+?) -->$",
    re.MULTILINE,
)


def page_marker(pdf_page: int, page_label: str) -> str:
    """Build a rendering-neutral Markdown comment for one PDF page."""
    safe_label = html.escape(page_label, quote=True).replace("--", "-&#45;")
    return f"<!-- pdf-page: {pdf_page}; page-label: {safe_label} -->"


def markdown_has_page_markers(
    markdown_path: Path,
    expected_page_count: int,
) -> bool:
    """Validate one ordered page marker per PDF page for cache hits."""
    if (
        not markdown_path.is_file()
        or not isinstance(expected_page_count, int)
        or isinstance(expected_page_count, bool)
        or expected_page_count < 1
    ):
        return False
    try:
        markdown = markdown_path.read_text(encoding="utf-8")
    except OSError:
        return False
    markers = list(PAGE_MARKER_PATTERN.finditer(markdown))
    if len(markers) != expected_page_count:
        return False
    if markdown.count(PAGE_MARKER_PREFIX) != expected_page_count:
        return False
    for expected_page, marker in enumerate(markers, start=1):
        if int(marker.group(1)) != expected_page or not marker.group(2).strip():
            return False
    return True
