from __future__ import annotations

from dataclasses import asdict, dataclass
from difflib import SequenceMatcher
import html
import json
from pathlib import Path
import re


TOKEN_PATTERN = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9]+(?:[.-][A-Za-zÀ-ÖØ-öø-ÿ0-9]+)*")


@dataclass
class TextDecision:
    block: int
    action: str
    similarity: float
    ocr_preview: str
    native_preview: str


def _tokens(value: str) -> list[str]:
    value = value.replace("\ufffe", "-").replace("–", "-").replace("—", "-")
    return TOKEN_PATTERN.findall(value.lower())


def _plain_markdown(value: str) -> str:
    value = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", value)
    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"```.*?```", " ", value, flags=re.DOTALL)
    value = re.sub(r"[$#*_`|{}\\]+", " ", value)
    return html.unescape(re.sub(r"\s+", " ", value)).strip()


def _similarity(left: str, right: str) -> float:
    return SequenceMatcher(None, _tokens(left), _tokens(right), autojunk=False).ratio()


def _extract_native_pages(input_pdf: Path) -> list[str]:
    import pypdfium2 as pdfium

    pages: list[str] = []
    document = pdfium.PdfDocument(str(input_pdf))
    try:
        for page in document:
            try:
                text_page = page.get_textpage()
                try:
                    pages.append(text_page.get_text_range() or "")
                finally:
                    text_page.close()
            finally:
                page.close()
    finally:
        document.close()
    return pages


def _flatten_native_text(pages: list[str]) -> str:
    value = "\n\n".join(pages).replace("\ufffe", "-")
    value = re.sub(r"([A-Za-z])-\s+([A-Za-z])", r"\1-\2", value)
    return re.sub(r"\s+", " ", value).strip()


def _is_prose_block(block: str, references_started: bool) -> bool:
    stripped = block.lstrip()
    if references_started or len(_tokens(_plain_markdown(block))) < 12:
        return False
    if stripped.startswith(("#", "line 1:", "Keywords—", "![", "```", "<")):
        return False
    return not any(marker in block for marker in ("$", "<table", "</table>"))


def _sequence_positions(haystack: list[str], needle: list[str]) -> list[int]:
    if not needle or len(needle) > len(haystack):
        return []
    return [
        index
        for index in range(len(haystack) - len(needle) + 1)
        if haystack[index : index + len(needle)] == needle
    ]


def _best_native_span(block: str, native_text: str) -> tuple[float, str]:
    ocr_tokens = _tokens(block)
    normalized_native = native_text.lower().replace("–", "-").replace("—", "-")
    native_matches = list(TOKEN_PATTERN.finditer(normalized_native))
    native_tokens = [match.group(0) for match in native_matches]
    if len(ocr_tokens) < 12 or len(native_tokens) < len(ocr_tokens):
        return 0.0, ""

    anchor_size = 4
    prefix_positions = _sequence_positions(native_tokens, ocr_tokens[:anchor_size])
    suffix_positions = _sequence_positions(native_tokens, ocr_tokens[-anchor_size:])
    best = (0.0, "")
    for prefix in prefix_positions:
        for suffix in suffix_positions:
            end_token = suffix + anchor_size
            if suffix <= prefix or end_token > len(native_matches):
                continue
            span_count = end_token - prefix
            length_ratio = span_count / len(ocr_tokens)
            if not 0.55 <= length_ratio <= 1.85:
                continue
            start_char = native_matches[prefix].start()
            end_char = native_matches[end_token - 1].end()
            while end_char < len(native_text) and native_text[end_char] in ".,;:!?)]}":
                end_char += 1
            candidate = native_text[start_char:end_char]
            score = _similarity(block, candidate)
            if score > best[0]:
                best = (score, candidate)
    return best


def _unexpected_text(ocr: str, native_text: str) -> bool:
    ocr_has_cjk = bool(re.search(r"[\u3400-\u9fff]", ocr))
    native_has_cjk = bool(re.search(r"[\u3400-\u9fff]", native_text))
    if ocr_has_cjk and not native_has_cjk:
        return True
    native_vocabulary = set(_tokens(native_text))
    ocr_tokens = _tokens(ocr)
    if not ocr_tokens:
        return False
    unknown_ratio = sum(token not in native_vocabulary for token in ocr_tokens) / len(
        ocr_tokens
    )
    return unknown_ratio > 0.25


def _restore_native_spacing(native: str, ocr: str) -> str:
    """Recover spaces that a PDF text layer omitted without trusting OCR wording."""
    native_matches = list(TOKEN_PATTERN.finditer(native))
    ocr_matches = list(TOKEN_PATTERN.finditer(ocr))
    ocr_tokens = [match.group(0) for match in ocr_matches]
    edits: list[tuple[int, int, str]] = []
    for native_match in native_matches:
        native_token = native_match.group(0).lower()
        for start in range(len(ocr_tokens)):
            for end in range(start + 2, min(len(ocr_tokens), start + 4) + 1):
                parts = ocr_tokens[start:end]
                if (
                    len(native_token) >= 10
                    and all(len(part) >= 2 for part in parts)
                    and "".join(part.lower() for part in parts) == native_token
                ):
                    edits.append(
                        (
                            native_match.start(),
                            native_match.end(),
                            " ".join(parts),
                        )
                    )
                    break
            else:
                continue
            break
    for start, end, replacement in reversed(edits):
        native = native[:start] + replacement + native[end:]
    return native


def _reconcile_small_replacements(ocr: str, native: str) -> str:
    """Fix isolated word substitutions while preserving OCR Markdown spacing."""
    normalized_ocr = ocr.replace("–", "-").replace("—", "-")
    normalized_native = native.replace("–", "-").replace("—", "-")
    ocr_matches = list(TOKEN_PATTERN.finditer(normalized_ocr))
    native_matches = list(TOKEN_PATTERN.finditer(normalized_native))
    ocr_tokens = [match.group(0).lower() for match in ocr_matches]
    native_tokens = [match.group(0).lower() for match in native_matches]
    edits: list[tuple[int, int, str]] = []
    for tag, i1, i2, j1, j2 in SequenceMatcher(
        None, ocr_tokens, native_tokens, autojunk=False
    ).get_opcodes():
        if tag != "replace" or i2 - i1 != j2 - j1 or not 1 <= i2 - i1 <= 2:
            continue
        old = ocr_tokens[i1:i2]
        new = native_tokens[j1:j2]
        if any(any(char.isdigit() for char in token) for token in old + new):
            continue
        replacement = native[native_matches[j1].start() : native_matches[j2 - 1].end()]
        edits.append((ocr_matches[i1].start(), ocr_matches[i2 - 1].end(), replacement))
    for start, end, replacement in reversed(edits):
        ocr = ocr[:start] + replacement + ocr[end:]
    return ocr


def hybridize_markdown_text(
    input_pdf: Path, markdown_path: Path, output_dir: Path
) -> dict[str, object]:
    """Use a reliable native text layer to correct OCR prose conservatively."""
    original_markdown = markdown_path.read_text(encoding="utf-8")
    ocr_raw_path = output_dir / f"{input_pdf.stem}.ocr.raw.md"
    ocr_raw_path.write_text(original_markdown, encoding="utf-8")

    pages = _extract_native_pages(input_pdf)
    native_text = "\n\n".join(pages).strip() + "\n"
    native_path = output_dir / f"{input_pdf.stem}.native.txt"
    native_path.write_text(native_text, encoding="utf-8")

    page_has_text = [len(_tokens(page)) >= 40 for page in pages]
    text_page_ratio = sum(page_has_text) / max(1, len(page_has_text))
    document_type = (
        "born_digital"
        if text_page_ratio >= 0.8
        else "mixed"
        if any(page_has_text)
        else "scanned"
    )

    decisions: list[TextDecision] = []
    review_count = 0
    replaced_count = 0
    final_markdown = original_markdown
    if document_type == "born_digital":
        flattened_native = _flatten_native_text(pages)
        blocks = re.split(r"(\n\s*\n)", original_markdown)
        references_started = False
        for index in range(0, len(blocks), 2):
            block = blocks[index]
            if re.search(r"^##\s+REFERENCES\s*$", block.strip(), flags=re.IGNORECASE):
                references_started = True
            if not _is_prose_block(block, references_started):
                continue

            plain = _plain_markdown(block)
            score, native = _best_native_span(plain, flattened_native)
            length_ratio = len(_tokens(native)) / max(1, len(_tokens(plain)))
            unexpected = _unexpected_text(plain, native_text)
            full_correction = (
                score >= 0.5
                and 0.55 <= length_ratio <= 1.85
                and (unexpected or score < 0.92)
            )
            if full_correction:
                blocks[index] = _restore_native_spacing(native, plain)
                replaced_count += 1
                action = "native_replaced"
            elif score >= 0.92:
                corrected = _reconcile_small_replacements(block, native)
                if corrected != block:
                    blocks[index] = corrected
                    replaced_count += 1
                    action = "native_corrected"
                else:
                    action = "ocr_kept"
            elif unexpected:
                review_count += 1
                action = "review"
            else:
                action = "ocr_kept"
            decisions.append(
                TextDecision(
                    block=index // 2 + 1,
                    action=action,
                    similarity=round(score, 4),
                    ocr_preview=plain[:240],
                    native_preview=native[:240],
                )
            )
        final_markdown = "".join(blocks)
        markdown_path.write_text(final_markdown, encoding="utf-8")

    native_ocr_similarity = _similarity(native_text, _plain_markdown(original_markdown))
    report_path = output_dir / "text_quality_report.json"
    report = {
        "document_type": document_type,
        "page_count": len(pages),
        "text_layer_page_ratio": round(text_page_ratio, 4),
        "native_ocr_similarity": round(native_ocr_similarity, 4),
        "replaced_block_count": replaced_count,
        "review_count": review_count,
        "native_text": str(native_path),
        "ocr_markdown": str(ocr_raw_path),
        "decisions": [asdict(decision) for decision in decisions],
    }
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return {
        "document_type": document_type,
        "text_blocks_replaced": replaced_count,
        "text_items_for_review": review_count,
        "text_quality_report": str(report_path),
        "native_text": str(native_path),
        "ocr_raw_markdown": str(ocr_raw_path),
    }
