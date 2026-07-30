from __future__ import annotations

from pathlib import Path
import sys
import unittest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from formula_repair import FormulaCandidate, _decision, align_formulas  # noqa: E402


class FormulaRepairTests(unittest.TestCase):
    def test_alignment_is_not_bound_to_two_column_detection_order(self) -> None:
        originals = [
            r"R=\{(t_{i},V_{i},f_{i})\mid f_{i}\in F\}",
            r"T_{min}=\min(T_{min}^{a},T_{min}^{b})",
        ]
        candidates = [
            FormulaCandidate(2, (900, 900, 1100, 940), r"C=(p,f,u,s)"),
            FormulaCandidate(
                2,
                (650, 1200, 1100, 1240),
                r"T_{min}=\min(T_{min}^{a},T_{min}^{b})",
            ),
            FormulaCandidate(
                2,
                (120, 1050, 520, 1090),
                r"R=\{(t_{i},V_{i},f_{i})\mid f_{i}\in F\}",
            ),
        ]

        aligned = align_formulas(originals, candidates, page_width=1200)

        self.assertEqual([item[1].latex for item in aligned], originals)
        self.assertEqual([item[2] for item in aligned], [1.0, 1.0])

    def test_low_similarity_candidate_never_repairs_malformed_formula(self) -> None:
        decision = _decision(
            1,
            r"\frac{a}{b",
            FormulaCandidate(1, (0, 0, 100, 40), r"C=(p,f,u,s)"),
            similarity=0.2,
        )

        self.assertEqual(decision.action, "review")
        self.assertEqual(decision.selected, r"\frac{a}{b")

    def test_high_similarity_candidate_can_repair_structure(self) -> None:
        decision = _decision(
            1,
            r"\frac{a}{b",
            FormulaCandidate(1, (0, 0, 100, 40), r"\frac{a}{b}"),
            similarity=0.96,
        )

        self.assertEqual(decision.action, "replaced")
        self.assertEqual(decision.selected, r"\frac{a}{b}")

    def test_semantic_conflict_blocks_replacement(self) -> None:
        decision = _decision(
            1,
            r"x=10",
            FormulaCandidate(1, (0, 0, 100, 40), r"x=11"),
            similarity=0.9,
        )

        self.assertEqual(decision.action, "review")
        self.assertIn("numeric tokens differ", decision.semantic_conflicts)

    def test_missing_second_stage_candidate_keeps_primary_for_review(self) -> None:
        aligned = align_formulas([r"x=1", r"y=2"], [], page_width=1200)

        self.assertEqual(len(aligned), 2)
        for index, (original, candidate, similarity) in enumerate(aligned, start=1):
            decision = _decision(index, original, candidate, similarity)
            self.assertEqual(decision.action, "review")
            self.assertEqual(decision.selected, original)


if __name__ == "__main__":
    unittest.main()
