from math import fsum
import json
from pathlib import Path
from random import Random
import unittest

import numpy as np
from vortex_math import metrics


def observation(points, xg=.1):
    return dict(minutes=90, total_points=points, expected_goals=xg, expected_assists=.1)


class PointsDistributionTests(unittest.TestCase):
    HISTORY = {
        1: [(1, observation(-2)), (2, observation(11)), (3, observation(20, .8))],
        2: [(1, observation(2)), (2, observation(6)), (3, observation(2))],
        3: [(1, observation(10)), (2, observation(14)), (3, observation(15))],
    }

    def forecast(self, expected_points=None):
        return metrics.candidate_points_distributions(
            self.HISTORY, 4, single_fixture_round=True, expected_points=expected_points,
        )

    def test_pmf_conserves_probability_and_haul_masses(self):
        forecast = self.forecast()
        tails = metrics.candidate_haul_probabilities(self.HISTORY, 4, single_fixture_round=True)
        for pid, info in forecast.items():
            pmf = info["pmf"]
            self.assertIn(-2, pmf)
            self.assertAlmostEqual(fsum(pmf.values()), 1)
            self.assertAlmostEqual(fsum(p for k, p in pmf.items() if k >= 10), tails[pid]["haul_10_probability"])
            self.assertAlmostEqual(fsum(p for k, p in pmf.items() if k >= 15), tails[pid]["haul_15_probability"])
            self.assertAlmostEqual(fsum(k * p for k, p in pmf.items()), info["expected_points"])
            self.assertGreater(info["variance"], 0)
        with self.assertRaises(TypeError):
            forecast[1]["pmf"][2] = 0.9

    def test_reconciles_supplied_xpts_without_shifting_haul_masses(self):
        baseline = self.forecast()
        targets = {pid: v["expected_points"] + 0.15 for pid, v in baseline.items()}
        adjusted = self.forecast(targets)
        for pid, v in adjusted.items():
            self.assertAlmostEqual(v["expected_points"], targets[pid], places=9)
            for cutoff in (10, 15):
                self.assertAlmostEqual(
                    fsum(p for score, p in v["pmf"].items() if score >= cutoff),
                    fsum(p for score, p in baseline[pid]["pmf"].items() if score >= cutoff),
                )

    def test_infeasible_mean_and_invalid_fixture_fail_closed(self):
        for targets in ({1: 100, 2: 5, 3: 7}, {1: 3, 2: 4, 3: None}, {1: 6}, {1: True, 2: 5, 3: 7}):
            with self.subTest(targets=targets), self.assertRaises(ValueError):
                self.forecast(targets)
        with self.assertRaises(ValueError):
            metrics.candidate_points_distributions(self.HISTORY, 4, single_fixture_round=False)


class CovarianceTests(unittest.TestCase):
    def test_psd_order_and_marginal_variances(self):
        rng = Random(654)
        p = {3: {-1: .5, 3: .5}, 10: {0: .5, 6: .5}, 1: {2: 1.0}, 5: {0: .75, 8: .25}}
        aligned = [(w, {pid: rng.uniform(-4, 9) for pid in p}) for w in range(1, 10)]
        v = metrics.candidate_points_covariance(p, aligned, target_gameweek=10)
        self.assertEqual(v["player_ids"], (1, 3, 5, 10))
        matrix = np.asarray(v["covariance"])
        np.testing.assert_allclose(matrix, matrix.T)
        np.testing.assert_allclose(np.diag(matrix), [0.0, 4.0, 12.0, 9.0])
        self.assertGreaterEqual(np.linalg.eigvalsh(matrix).min(), -1e-12)
        self.assertEqual(v, metrics.candidate_points_covariance(
            dict(reversed(list(p.items()))), aligned, target_gameweek=10,
        ))

    def test_signed_correlation_with_shrinkage(self):
        pmfs = {1: {0: .5, 4: .5}, 2: {0: .5, 6: .5}}
        rows = [(w, {1: v, 2: -v}) for w, v in enumerate([-3, 3, -1, 1], 1)]
        matrix = metrics.candidate_points_covariance(pmfs, rows, target_gameweek=5)["covariance"]
        self.assertAlmostEqual(matrix[0][1], -3.0)
        self.assertAlmostEqual(matrix[1][0], -3.0)

    def test_rejects_misaligned_or_future_or_unidentified_residuals(self):
        p = {1: {0: .5, 4: .5}, 2: {0: .5, 6: .5}}
        rows = [(w, {1: w, 2: w}) for w in range(1, 5)]
        for data in (rows[:3], rows[1:] + [rows[0]], rows[:-1] + [(5, {1: 4, 2: 4})],
                     rows[:-1] + [(4, {1: 4})], [(w, {1: 1, 2: w}) for w in range(1, 5)]):
            with self.subTest(data=data), self.assertRaises(ValueError):
                metrics.candidate_points_covariance(p, data, target_gameweek=5)

    def test_frozen_retrospective_report_stays_provisional(self):
        r = json.loads(Path(__file__).with_name("points_risk_report.json").read_text())
        d = r["distribution"]
        c = r["covariance"]["benchmark"]
        self.assertEqual(r["scope"], "retrospective_research_only")
        self.assertEqual(d["candidate"]["rows"], 2766)
        self.assertEqual(c["pairs"], 855)
        self.assertLess(d["candidate"]["crps"], d["empirical"]["crps"])
        self.assertLess(c["candidate_mse"], c["zero_covariance_mse"])


if __name__ == "__main__":
    unittest.main()
