import json
from pathlib import Path
import unittest

from start_probability_validation import BASELINE, GRID, REVIEW, SELECTION, prior_rounds_at_origin
from vortex_math import metrics
from vortex_math._core.start_probability import candidate_start_probability


class StartProbabilityTests(unittest.TestCase):
    def test_selected_interface_agrees_with_replay(self):
        history = [(5, True), (6, True), (8, False), (9, True)]
        self.assertAlmostEqual(
            metrics.candidate_start_probability(history, target_gameweek=10, prior_probability=0.45),
            candidate_start_probability(
                history, target_gameweek=10, prior_probability=0.45, prior_weight=0.5, half_life=1.5,
            ),
        )

    def test_omitted_observation_differs_from_confirmed_non_start(self):
        kwargs = {"target_gameweek": 9, "prior_probability": 0.45}
        known_start = metrics.candidate_start_probability([(7, True)], **kwargs)
        missed_start = metrics.candidate_start_probability([(7, True), (8, False)], **kwargs)
        recent_start = metrics.candidate_start_probability([(8, True)], **kwargs)
        self.assertTrue(0 < missed_start < known_start < recent_start < 1)

    def test_substitute_appearance_is_a_non_start(self):
        self.assertAlmostEqual(
            metrics.candidate_start_probability([(8, False)], target_gameweek=9, prior_probability=0.45),
            0.5 * 0.45 / 1.5,
        )

    def test_rejects_missing_target_duplicate_and_unattributed_input(self):
        for history in ([], [(9, True)], [(10, False)], [(7, False), (7, True)], [(7, 2)], [(7, 1)]):
            with self.subTest(history=history), self.assertRaises(ValueError):
                metrics.candidate_start_probability(history, target_gameweek=9, prior_probability=0.45)

    def test_rejects_invalid_prior(self):
        for prior in (0, 1, float("inf"), float("nan"), False):
            with self.subTest(prior=prior), self.assertRaises(ValueError):
                metrics.candidate_start_probability([(7, False)], target_gameweek=9, prior_probability=prior)

    def test_origin_excludes_prior_slate_with_late_fixture(self):
        archive = {
            "bootstrap": {"events": [{"id": 4, "deadline_time": "2026-09-08T15:00:00Z"}]},
            "fixtures": [
                {"event": 1, "kickoff_time": "2026-09-01T13:00:00Z"},
                {"event": 2, "kickoff_time": "2026-09-08T10:00:00Z"},
                {"event": 3, "kickoff_time": "2026-09-06T10:00:00Z"},
                {"event": 4, "kickoff_time": "2026-09-08T16:00:00Z"},
            ],
        }
        self.assertEqual(prior_rounds_at_origin(archive, 4), [1, 3])

    def test_frozen_review_outperforms_existing_baseline(self):
        report = json.loads(Path(__file__).with_name("start_probability_report.json").read_text())
        selected = tuple(report["selected_prior_weight_half_life"])
        self.assertEqual(selected, (0.5, 1.5))
        self.assertEqual(tuple(report["baseline"]), BASELINE)
        self.assertIn(selected, GRID)
        self.assertLess(SELECTION[1], REVIEW[0])
        self.assertEqual(report["release"], "research_only")
        review = report["review"]
        self.assertEqual(review["selected"]["rows"], 2766)
        for name in ("brier", "log_loss"):
            self.assertLess(review["selected"][name], review["previous_shrunk_recent"][name])


if __name__ == "__main__":
    unittest.main()
