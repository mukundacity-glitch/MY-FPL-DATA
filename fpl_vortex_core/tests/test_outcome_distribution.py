import unittest

from fpl_vortex_core.player_math.outcome_distribution import (
    fixture_pmf, gameweek_distribution, poisson_pmf, summarize_pmf)


class OutcomeDistributionTests(unittest.TestCase):
    def row(self, **extra):
        base = dict(position="MID", appearance_probability=0.9, start_probability=0.8,
                    sixty_minute_probability=0.75, expected_minutes=70,
                    expected_goals=0.35, expected_assists=0.2,
                    clean_sheet_earning_probability=0.25, defcon_probability=0.2,
                    bonus_1_probability=0.08, bonus_2_probability=0.05, bonus_3_probability=0.03,
                    decision_ready=True)
        base.update(extra)
        return base

    def test_poisson_mass_is_one(self):
        masses = poisson_pmf(0.4, 4)
        self.assertAlmostEqual(sum(masses), 1.0, places=9)

    def test_quantiles_and_haul_probabilities_are_ordered(self):
        summary = summarize_pmf(fixture_pmf(self.row()))
        self.assertLessEqual(summary["p10_points"], summary["p25_points"])
        self.assertLessEqual(summary["p25_points"], summary["p50_points"])
        self.assertLessEqual(summary["p50_points"], summary["p75_points"])
        self.assertLessEqual(summary["p75_points"], summary["p90_points"])
        self.assertGreaterEqual(summary["p_10plus"], summary["p_15plus"])
        self.assertGreater(summary["std"], 0)
        self.assertAlmostEqual(sum(summary["pmf"].values()), 1.0, places=9)

    def test_blank_and_blocked_rows(self):
        blank = gameweek_distribution([])
        self.assertEqual(blank["p50_points"], 0)
        self.assertIsNone(fixture_pmf(self.row(decision_ready=False)))
        dgw = gameweek_distribution([self.row(), self.row(expected_goals=0.1)])
        self.assertGreaterEqual(dgw["p90_points"], dgw["p10_points"])
