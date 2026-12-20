import json
from pathlib import Path
import unittest

from vortex_math import metrics


class FixtureAwardTests(unittest.TestCase):
    def test_first_and_third_ties_can_award_more_than_three_players(self):
        awards = metrics.allocate_fixture_bonus({4: 21, 2: 25, 1: 25, 3: 21, 5: 21, 6: 19})
        self.assertEqual(awards, {1: 3, 2: 3, 3: 1, 4: 1, 5: 1, 6: 0})

    def test_second_and_third_ties(self):
        self.assertEqual(metrics.allocate_fixture_bonus({1: 25, 2: 24, 3: 24, 4: 20}),
                         {1: 3, 2: 2, 3: 2, 4: 0})
        self.assertEqual(metrics.allocate_fixture_bonus({1: 25, 2: 24, 3: 21, 4: 21}),
                         {1: 3, 2: 2, 3: 1, 4: 1})

    def test_signed_scores_are_ranked_and_malformed_entries_rejected(self):
        self.assertEqual(metrics.allocate_fixture_bonus({1: -1, 2: -2, 3: -3, 4: -4})[1], 3)
        for scores in ({1: 23, 2: 22}, {1: True, 2: 21, 3: 19}, {1: 23, 2: 21.0, 3: 19}):
            with self.subTest(scores=scores), self.assertRaises(ValueError):
                metrics.allocate_fixture_bonus(scores)


class FixtureForecastTests(unittest.TestCase):
    TEAMS = {1: tuple(range(1, 13)), 2: tuple(range(13, 25))}
    WEIGHTS = {pid: (0 if pid in (12, 24) else 0.3) for pid in range(1, 25)}
    HISTORY = {pid: [(1, pid - 4), (2, pid + 6)] for pid in WEIGHTS}

    def forecast(self, teams=TEAMS, weights=WEIGHTS, history=HISTORY):
        return metrics.candidate_fixture_bonus(teams, weights, history, fixture_id=117, target_gameweek=3)

    def test_complete_prediction_id_order_and_forced_eleven(self):
        first = self.forecast()
        second = self.forecast(
            {2: self.TEAMS[2][::-1], 1: self.TEAMS[1][::-1]},
            dict(reversed(list(self.WEIGHTS.items()))), dict(reversed(list(self.HISTORY.items()))),
        )
        self.assertEqual(first, second)
        for pid, vals in first.items():
            p = vals["bonus_probabilities"]
            self.assertAlmostEqual(sum(p), 1.0)
            self.assertAlmostEqual(sum(i*x for i, x in enumerate(p)), vals["expected_bonus"])
            self.assertEqual(vals["appearance_probability"], 0 if pid in (12, 24) else 1)
        self.assertEqual(first[12]["bonus_probabilities"], (1.0, 0.0, 0.0, 0.0))
        self.assertEqual(first[24]["expected_bps"], 0)
        with self.assertRaises(TypeError):
            first[12]["expected_bonus"] = 3

    def test_rejects_unknown_overlap_future_and_impossible_club(self):
        invalid = [
            ({1: self.TEAMS[1], 2: (1, *self.TEAMS[2][1:])}, self.WEIGHTS, self.HISTORY),
            (self.TEAMS, self.WEIGHTS | {1: 0}, self.HISTORY),
            (self.TEAMS, self.WEIGHTS, self.HISTORY | {1: [(3, 20)]}),
            (self.TEAMS, self.WEIGHTS, self.HISTORY | {1: []}),
        ]
        for teams, weights, history in invalid:
            with self.assertRaises(ValueError):
                self.forecast(teams, weights, history)

    def test_report_retains_measured_tradeoff_and_attribution(self):
        report = json.loads(Path(__file__).with_name("fixture_bonus_report.json").read_text())
        self.assertEqual(report["scope"], "retrospective_research_only")
        self.assertEqual(report["observed_allocation"]["fixtures"], 150)
        self.assertEqual(report["observed_allocation"]["awarding_ties"], 46)
        self.assertEqual(report["coverage"]["winners_in_cohort"], 193)
        c, b = report["bonus"]["candidate"], report["bonus"]["historical_rate"]
        self.assertLess(c["brier"], b["brier"])
        self.assertGreater(c["bonus_points_mae"], b["bonus_points_mae"])


if __name__ == "__main__":
    unittest.main()
