from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

DISPLAY_MATH_PATTERN = re.compile(r"\$\$(.*?)\$\$", re.DOTALL)


@dataclass
class FormulaCandidate:
    page: int
    bbox: tuple[float, float, float, float]
    latex: str


@dataclass
class FormulaDecision:
    index: int
    page: int
    bbox: tuple[float, float, float, float]
    original: str
    candidate: str
    similarity: float
    original_quality_issues: list[str]
    candidate_quality_issues: list[str]
    semantic_conflicts: list[str]
    action: str
    selected: str
    crop: str | None = None


def normalize_latex(value: str) -> str:
    value = value.strip().strip("$")
    value = re.sub(r"\\(?:left|right|thinspace|negthinspace|,|;|:|!)", "", value)
    value = re.sub(r"\\(?:mathbf|boldsymbol|mathrm|operatorname)\{([^{}]*)\}", r"\1", value)
    value = re.sub(r"\s+", "", value)
    return value


def latex_quality_issues(value: str) -> list[str]:
    issues: list[str] = []
    depth = 0
    escaped = False
    for char in value:
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth < 0:
                issues.append("unbalanced braces")
                break
    if depth != 0 and "unbalanced braces" not in issues:
        issues.append("unbalanced braces")

    environment_stack: list[str] = []
    for token in re.finditer(r"\\(begin|end)\{([^{}]+)\}", value):
        action, environment = token.groups()
        if action == "begin":
            environment_stack.append(environment)
        elif not environment_stack or environment_stack.pop() != environment:
            issues.append("unbalanced LaTeX environments")
            environment_stack.clear()
            break
    if environment_stack and "unbalanced LaTeX environments" not in issues:
        issues.append("unbalanced LaTeX environments")

    suspicious_patterns = [
        (r"\\operatorname\{[cC]\s+o\s+s\}", "spaced cosine token"),
        (r"\\operatorname\{[sS]\s+i\s+n\}", "spaced sine token"),
        (r"\\mathrm\{[^{}]*~[a-zA-Z]~[^{}]*\}", "fragmented roman token"),
        (r"\\underset\{[^{}]+\}\{\\Delta\s*[tx]\}", "stacked term likely intended as a fraction"),
        (
            r"\\begin\{(?:small)?matrix\}[^$]*?\\Delta\s*[xt][^$]*?\\\\[^$]*?(?:\\tau|\\Delta\s*t)[^$]*?\\end\{(?:small)?matrix\}",
            "stacked terms likely intended as a fraction",
        ),
        (
            r"\\begin\{array\}\{c\}[^$]*?\\Delta\s*[xt][^$]*?\\\\[^$]*?\\Delta\s*t[^$]*?\\end\{array\}",
            "array used where a fraction is expected",
        ),
    ]
    for pattern, message in suspicious_patterns:
        if re.search(pattern, value, flags=re.DOTALL):
            issues.append(message)
    return list(dict.fromkeys(issues))


def latex_semantic_conflicts(original: str, candidate: str) -> list[str]:
    """Find high-confidence semantic differences that must block replacement."""
    conflicts: list[str] = []
    number_pattern = re.compile(r"(?<![A-Za-z])\d+(?:\.\d+)?")
    original_numbers = number_pattern.findall(original)
    candidate_numbers = number_pattern.findall(candidate)
    if original_numbers != candidate_numbers:
        conflicts.append("numeric tokens differ")

    operator_pattern = re.compile(
        r"\\(?:min|max|sum|prod|int|geq|leq|neq|approx|in|notin|subset|supset)\b"
        r"|(?<!\\)[=<>±×÷]"
    )
    original_operators = operator_pattern.findall(original)
    candidate_operators = operator_pattern.findall(candidate)
    if original_operators != candidate_operators:
        conflicts.append("operators differ")
    return conflicts


def _numbers(value: Any) -> list[float]:
    if isinstance(value, (int, float)):
        return [float(value)]
    if isinstance(value, (list, tuple)):
        output: list[float] = []
        for item in value:
            output.extend(_numbers(item))
        return output
    return []


def _bbox(value: Any) -> tuple[float, float, float, float] | None:
    numbers = _numbers(value)
    if len(numbers) == 4:
        x1, y1, x2, y2 = numbers
        return (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))
    if len(numbers) >= 8 and len(numbers) % 2 == 0:
        xs = numbers[0::2]
        ys = numbers[1::2]
        return (min(xs), min(ys), max(xs), max(ys))
    return None


def collect_formula_candidates(
    input_pdf: Path, device: str = "gpu:0"
) -> list[FormulaCandidate]:
    if device.startswith("gpu"):
        from run_mcp import configure_nvidia_dll_directories

        configure_nvidia_dll_directories()
    os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")

    from paddleocr import FormulaRecognitionPipeline

    pipeline = FormulaRecognitionPipeline(
        formula_recognition_model_name="PP-FormulaNet_plus-L",
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_layout_detection=True,
        device=device,
    )
    candidates: list[FormulaCandidate] = []
    for page_number, result in enumerate(pipeline.predict(str(input_pdf)), start=1):
        data = result.json["res"]
        for formula in data.get("formula_res_list", []):
            box = _bbox(formula.get("dt_polys"))
            latex = str(formula.get("rec_formula", "")).strip().strip("$")
            if box is not None and latex:
                candidates.append(
                    FormulaCandidate(page=page_number, bbox=box, latex=latex)
                )
    candidates.sort(key=lambda item: (item.page, item.bbox[1], item.bbox[0]))
    return candidates


def _page_width(input_pdf: Path) -> float:
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(str(input_pdf))
    try:
        page = document[0]
        try:
            width, _ = page.get_size()
            return float(width) * 2.0
        finally:
            page.close()
    finally:
        document.close()


def _match_score(original: str, candidate: FormulaCandidate, page_width: float) -> float:
    original_norm = normalize_latex(original)
    candidate_norm = normalize_latex(candidate.latex)
    similarity = SequenceMatcher(None, original_norm, candidate_norm).ratio()
    x1, _, x2, _ = candidate.bbox
    width_ratio = max(0.0, x2 - x1) / page_width
    center = ((x1 + x2) / 2.0) / page_width
    # Display equations in multi-column papers are normally centered within a
    # column, not necessarily within the full page.
    center_distance = min(abs(center - target) for target in (0.25, 0.5, 0.75))
    center_score = max(0.0, 1.0 - center_distance / 0.15)
    width_score = min(1.0, width_ratio / 0.25)
    length_score = min(len(original_norm), len(candidate_norm)) / max(
        1, len(original_norm), len(candidate_norm)
    )
    small_fragment_penalty = 0.75 if width_ratio < 0.045 else 0.0
    return (
        10.0 * similarity
        + 0.25 * center_score
        + 0.25 * width_score
        + 0.25 * length_score
        - small_fragment_penalty
    )


def align_formulas(
    originals: list[str], candidates: list[FormulaCandidate], page_width: float
) -> list[tuple[str, FormulaCandidate, float]]:
    count_original = len(originals)
    count_candidate = len(candidates)
    if count_original == 0:
        return []

    # The OCR Markdown follows reading order, while formula detection commonly
    # follows page y/x order. Those orders disagree in two-column documents.
    # Match globally by recognition similarity and use geometry only as a weak
    # tie-breaker, so inline formulas cannot displace a near-identical display
    # formula merely because they occur earlier on the page.
    ranked_pairs = sorted(
        (
            (_match_score(original, candidate, page_width), original_index, candidate_index)
            for original_index, original in enumerate(originals)
            for candidate_index, candidate in enumerate(candidates)
        ),
        reverse=True,
    )
    assignments: dict[int, int] = {}
    used_candidates: set[int] = set()
    for _, original_index, candidate_index in ranked_pairs:
        if original_index in assignments or candidate_index in used_candidates:
            continue
        assignments[original_index] = candidate_index
        used_candidates.add(candidate_index)
        if len(assignments) == count_original:
            break

    pairs: list[tuple[str, FormulaCandidate, float]] = []
    for original_index, original in enumerate(originals):
        candidate_index = assignments.get(original_index)
        if candidate_index is None:
            pairs.append(
                (
                    original,
                    FormulaCandidate(page=0, bbox=(0.0, 0.0, 0.0, 0.0), latex=""),
                    0.0,
                )
            )
            continue
        candidate = candidates[candidate_index]
        similarity = SequenceMatcher(
            None, normalize_latex(original), normalize_latex(candidate.latex)
        ).ratio()
        pairs.append((original, candidate, similarity))
    return pairs


def _decision(
    index: int,
    original: str,
    candidate: FormulaCandidate,
    similarity: float,
) -> FormulaDecision:
    original_issues = latex_quality_issues(original)
    candidate_issues = latex_quality_issues(candidate.latex)
    semantic_conflicts = latex_semantic_conflicts(original, candidate.latex)

    if candidate_issues:
        action = "kept_primary"
        selected = original
    elif semantic_conflicts or similarity < 0.82:
        action = "review"
        selected = original
    elif original_issues and similarity >= 0.92:
        action = "replaced"
        selected = candidate.latex
    elif original_issues:
        action = "review"
        selected = original
    else:
        action = "verified"
        selected = original

    return FormulaDecision(
        index=index,
        page=candidate.page,
        bbox=candidate.bbox,
        original=original,
        candidate=candidate.latex,
        similarity=round(similarity, 4),
        original_quality_issues=original_issues,
        candidate_quality_issues=candidate_issues,
        semantic_conflicts=semantic_conflicts,
        action=action,
        selected=selected,
    )


def save_formula_crops(
    input_pdf: Path, output_dir: Path, decisions: list[FormulaDecision]
) -> None:
    import pypdfium2 as pdfium

    crops_dir = output_dir / "formula_crops"
    crops_dir.mkdir(parents=True, exist_ok=True)
    decisions_by_page: dict[int, list[FormulaDecision]] = {}
    for decision in decisions:
        if decision.page <= 0 or decision.bbox == (0.0, 0.0, 0.0, 0.0):
            continue
        decisions_by_page.setdefault(decision.page, []).append(decision)

    document = pdfium.PdfDocument(str(input_pdf))
    try:
        for page_number, page_decisions in decisions_by_page.items():
            page = document[page_number - 1]
            try:
                bitmap = page.render(scale=2.0)
                try:
                    image = bitmap.to_pil()
                finally:
                    bitmap.close()
                for decision in page_decisions:
                    x1, y1, x2, y2 = decision.bbox
                    padding = 10
                    crop_box = (
                        max(0, int(x1) - padding),
                        max(0, int(y1) - padding),
                        min(image.width, int(x2) + padding),
                        min(image.height, int(y2) + padding),
                    )
                    crop_name = f"formula-{decision.index:03d}-page-{page_number:03d}.png"
                    image.crop(crop_box).save(crops_dir / crop_name)
                    decision.crop = f"formula_crops/{crop_name}"
            finally:
                page.close()
    finally:
        document.close()


def write_review(output_dir: Path, decisions: list[FormulaDecision]) -> Path:
    review_path = output_dir / "formula_review.md"
    review_items = [decision for decision in decisions if decision.action == "review"]
    lines = [
        "# Formula repair review",
        "",
        "Only formulas that remain ambiguous after the second recognition stage are listed.",
        "",
    ]
    if not review_items:
        lines.append("No formulas require manual review.")
    for decision in review_items:
        lines.extend(
            [
                f"## Formula {decision.index} (page {decision.page})",
                "",
                f"![Formula crop]({decision.crop})" if decision.crop else "",
                "",
                f"Similarity: `{decision.similarity}`",
                "",
                "Primary result:",
                "",
                "```latex",
                decision.original,
                "```",
                "",
                "PP-FormulaNet_plus-L result:",
                "",
                "```latex",
                decision.candidate,
                "```",
                "",
            ]
        )
    review_path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
    return review_path


def repair_markdown_formulas(
    input_pdf: Path,
    markdown_path: Path,
    output_dir: Path,
    device: str = "gpu:0",
) -> dict[str, object]:
    original_markdown = markdown_path.read_text(encoding="utf-8")
    matches = list(DISPLAY_MATH_PATTERN.finditer(original_markdown))
    originals = [match.group(1).strip() for match in matches]
    raw_path = output_dir / f"{input_pdf.stem}.pre_formula.md"
    raw_path.write_text(original_markdown, encoding="utf-8")

    candidates = collect_formula_candidates(input_pdf, device)
    aligned = align_formulas(originals, candidates, _page_width(input_pdf))
    decisions = [
        _decision(index, original, candidate, similarity)
        for index, (original, candidate, similarity) in enumerate(aligned, start=1)
    ]

    decision_iter = iter(decisions)

    def replace_formula(match: re.Match[str]) -> str:
        decision = next(decision_iter)
        return f"$$ {decision.selected} $$"

    repaired_markdown = DISPLAY_MATH_PATTERN.sub(replace_formula, original_markdown)
    markdown_path.write_text(repaired_markdown, encoding="utf-8")

    save_formula_crops(input_pdf, output_dir, decisions)
    review_path = write_review(output_dir, decisions)
    report_path = output_dir / "formula_repair_report.json"
    report = {
        "model": "PP-FormulaNet_plus-L",
        "display_formula_count": len(originals),
        "detected_math_region_count": len(candidates),
        "aligned_formula_count": len(decisions),
        "replaced_count": sum(item.action == "replaced" for item in decisions),
        "review_count": sum(item.action == "review" for item in decisions),
        "verified_count": sum(
            item.action in {"verified", "kept_primary"} for item in decisions
        ),
        "raw_markdown": str(raw_path),
        "repaired_markdown": str(markdown_path),
        "review_markdown": str(review_path),
        "formulas": [asdict(decision) for decision in decisions],
    }
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return {
        "formula_model": report["model"],
        "display_formulas": report["display_formula_count"],
        "formulas_replaced": report["replaced_count"],
        "formulas_for_review": report["review_count"],
        "formula_report": str(report_path),
        "formula_review": str(review_path),
        "raw_markdown": str(raw_path),
    }
