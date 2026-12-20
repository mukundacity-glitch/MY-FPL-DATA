import json
from pathlib import Path
import unittest

from haul_ladder_validation import INCUMBENT, ladder_scores
from vortex_math import metrics


def row(points, minutes=90, xg=0.2, xa=0.1):
    return {"total_points": points, "minutes": minutes, "expected_goals": xg, "expected_assists": xa}


class HaulLadderTests(unittest.TestCase):
    def test_nested_and_immutable_probability_output(self):
        history = {
            1: [(1, row(16, xg=0.8)), (2, row(11, xg=0.5))],
            2: [(1, row(3)), (2, row(0, minutes=0, xg=0, xa=0))],
            3: [(1, row(2)), (2, row(2))],
        }
        result = metrics.candidate_haul_probabilities(history, 3, single_fixture_round=True)
        self.assertEqual(set(history), set(result))
        for v in result.values():
            self.assertTrue(0 <= v["haul_15_probability"] <= v["haul_10_probability"] <= 1)
        self.assertGreater(result[1]["haul_10_probability"], result[2]["haul_10_probability"])
        with self.assertRaises(TypeError):
            result[1]["haul_15_probability"] = 1

    def test_no_prior_events_returns_zero_for_both_thresholds(self):
        result = metrics.candidate_haul_probabilities(
            {1: [(1, row(3))], 2: [(1, row(9))]}, 2, single_fixture_round=True
        )
        self.assertEqual(result[1], {"haul_10_probability": 0.0, "haul_15_probability": 0.0})

    def test_rejects_future_and_duplicate_rows_and_unverified_fixture_shape(self):
        for history, verified in (
            ({1: [(2, row(10))]}, True),
            ({1: [(1, row(3)), (1, row(10))]}, True),
            ({1: [(1, row(3, minutes=120))]}, True),
            ({1: [(1, row(3))]}, False),
            ({1: [(1, row(3))]}, 1),
            ({1: [(1, row(0, minutes=0))]}, True),
            ({1: [(1, row(3, xg=float("nan")))]}, True),
        ):
            with self.subTest(history=history, verified=verified), self.assertRaises(ValueError):
                metrics.candidate_haul_probabilities(history, 2, single_fixture_round=verified)

    def test_thresholds_and_class_score_at_boundaries(self):
        scores = ladder_scores([(0.4, 0.1, 9), (0.7, 0.2, 10), (0.8, 0.3, 14), (0.9, 0.7, 15)])
        self.assertEqual(scores["10"]["events"], 3)
        self.assertEqual(scores["15"]["events"], 1)
        self.assertEqual(scores["zero_probability_actual_class"], 0)
        with self.assertRaises(ValueError):
            ladder_scores([(0.1, 0.2, 10)])

    def test_frozen_report_improves_p10_preserves_p15(self):
        report = json.loads(Path(__file__).with_name("haul_ladder_report.json").read_text())
        review = report["review"]
        old, new = review[INCUMBENT], review[report["selected"]]
        self.assertEqual(report["scope"], "retrospective_research_only")
        self.assertEqual(new["10"]["rows"], 2766)
        self.assertEqual(new["10"]["events"], 91)
        self.assertEqual(new["15"]["events"], 11)
        self.assertLess(new["10"]["brier"], old["10"]["brier"])
        self.assertLess(new["10"]["log_loss"], old["10"]["log_loss"])
        self.assertEqual(new["15"], old["15"])
        self.assertLess(new["joint_log_loss"], old["joint_log_loss"])
        self.assertTrue(all(f["max_change_to_previous_p15"] == 0 for f in report["review_folds"]))


if __name__ == "__main__":
    unittest.main()
