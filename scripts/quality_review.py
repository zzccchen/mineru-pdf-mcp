from __future__ import annotations

import json
from pathlib import Path


def _read_json(path: Path) -> dict[str, object]:
    if not path.is_file():
        return {}
    value = json.loads(path.read_text(encoding="utf-8"))
    return value if isinstance(value, dict) else {}


def write_conversion_review(output_dir: Path) -> dict[str, object]:
    """Create one concise review file only when automation remains uncertain."""
    text_report = _read_json(output_dir / "text_quality_report.json")
    formula_report = _read_json(output_dir / "formula_repair_report.json")
    text_items = [
        item
        for item in text_report.get("decisions", [])
        if isinstance(item, dict) and item.get("action") == "review"
    ]
    formula_items = [
        item
        for item in formula_report.get("formulas", [])
        if isinstance(item, dict) and item.get("action") == "review"
    ]

    review_path = output_dir / "conversion_review.md"
    if not text_items and not formula_items:
        review_path.unlink(missing_ok=True)
        return {"quality_status": "ready", "review": None}

    lines = [
        "# Conversion review",
        "",
        "Only items that could not be resolved safely by the automatic workflow are listed.",
        "",
    ]
    if text_items:
        lines.extend(["## Text", ""])
        for item in text_items:
            lines.extend(
                [
                    f"### Block {item.get('block', '?')}",
                    "",
                    f"Similarity: `{item.get('similarity', '?')}`",
                    "",
                    "OCR:",
                    "",
                    f"> {item.get('ocr_preview', '')}",
                    "",
                    "Closest native text:",
                    "",
                    f"> {item.get('native_preview', '')}",
                    "",
                ]
            )
    if formula_items:
        lines.extend(["## Formulas", ""])
        for item in formula_items:
            crop = item.get("crop")
            lines.extend(
                [
                    f"### Formula {item.get('index', '?')} (page {item.get('page', '?')})",
                    "",
                    f"![Formula crop]({crop})" if crop else "",
                    "",
                    f"Similarity: `{item.get('similarity', '?')}`",
                    "",
                    "Primary:",
                    "",
                    "```latex",
                    str(item.get("original", "")),
                    "```",
                    "",
                    "Second-stage candidate:",
                    "",
                    "```latex",
                    str(item.get("candidate", "")),
                    "```",
                    "",
                ]
            )
    review_path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
    return {"quality_status": "review_required", "review": str(review_path)}
