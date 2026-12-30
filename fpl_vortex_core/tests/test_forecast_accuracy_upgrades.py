import unittest

from fpl_vortex_core.decision_engine.scenarios import (
    build_scenarios, lhs_uniforms, reduce_scenarios, sample_pilot)
from fpl_vortex_core.player_math.match_bps import award_bonus, base_award_sum
from fpl_vortex_core.player_math.shrinkage_calibration import (
    calibration_plan, empirical_bayes_position)
from fpl_vortex_core.player_math.tail_risk import cliff_state
from fpl_vortex_core.team_math.dixon_coles import probabilities, score_matrix


class ForecastAccuracyUpgradeTests(unittest.TestCase):
    def test_dixon_coles_normalizes_and_changes_low_scores(self):
        matrix, rho = score_matrix(1.4, 1.1, -0.08)
        mass = sum(sum(row) for row in matrix)
        self.assertAlmostEqual(mass, 1.0, places=9)
        probs = probabilities(1.4, 1.1, -0.08)
        self.assertAlmostEqual(
            probs["home_win_probability"] + probs["draw_probability"] + probs["away_win_probability"],
            1.0, places=9)
        independent_00 = matrix[0][0]
        self.assertGreater(independent_00, 0.0)
        self.assertLess(rho, 0.0)
        self.assertGreater(probs["home_clean_sheet_probability"], 0.0)
        self.assertLess(probs["home_clean_sheet_probability"], 1.0)

    def test_match_bps_zero_sum_and_ties(self):
        awards = award_bonus([(1, 30, 1.0), (2, 20, 1.0), (3, 10, 1.0), (4, 5, 1.0)])
        self.assertEqual(awards[1], 3.0)
        self.assertEqual(awards[2], 2.0)
        self.assertEqual(awards[3], 1.0)
        self.assertEqual(awards[4], 0.0)
        self.assertAlmostEqual(base_award_sum([(1, 30, 1.0), (2, 20, 1.0), (3, 10, 1.0)]), 6.0)
        tied = award_bonus([(1, 25, 1.0), (2, 25, 1.0), (3, 10, 1.0)])
        self.assertEqual(tied[1], 3.0)
        self.assertEqual(tied[2], 3.0)
        self.assertEqual(tied[3], 1.0)

    def test_yellow_card_cliff(self):
        self.assertEqual(cliff_state(4, 17)["yellow_card_cliff"], "one_from_gw19_ban")
        self.assertEqual(cliff_state(5, 17)["yellow_card_cliff"], "gw19_threshold_reached")
        self.assertEqual(cliff_state(9, 30)["yellow_card_cliff"], "one_from_gw32_ban")
        self.assertEqual(cliff_state(3, 17)["yellow_card_cliff"], "none")
        self.assertEqual(cliff_state(4, 20)["yellow_card_cliff"], "none")

    def test_empirical_bayes_shrinks_and_stays_gated(self):
        shrunk = empirical_bayes_position([0.3, 0.4], prior_sd=0.4)
        self.assertLess(abs(shrunk["shrunk"]), abs(shrunk["raw"]) + 1e-12)
        plan = calibration_plan({"2026-27 GW15": {"position_bias": {"DEF": 0.3, "MID": -0.2}}})
        self.assertFalse(plan["apply_corrections"])
        self.assertFalse(plan["ready"])

    def test_scenario_reduction_probabilities_and_moments(self):
        uniforms = lhs_uniforms(32, 4, seed=7)
        self.assertEqual(len(uniforms), 32)
        self.assertTrue(all(0 < u < 1 for row in uniforms for u in row))
        team = [dict(fixture_id=1, gameweek=17, home_team_id=1, away_team_id=2,
                     model_lambda_home=1.5, model_lambda_away=1.0)]
        players = [dict(player_id=i, fixture_id=1, gameweek=17, team_id=1 if i < 3 else 2,
                        position="MID", decision_ready=True, expected_goals=0.2,
                        expected_assists=0.1, expected_minutes=70, card_probability=0.1,
                        minutes_bins={"0": 0.1, "1-59": 0.1, "60-89": 0.2, "90": 0.6})
                   for i in range(1, 5)]
        pilots = sample_pilot(team, players, n=80, seed=11, gameweek=17)
        reduced, quality = reduce_scenarios(pilots, [1, 2, 3, 4], keep=16, seed=11)
        self.assertGreaterEqual(len(reduced), 16)
        self.assertLessEqual(len(reduced), 24)
        self.assertAlmostEqual(quality["probability_sum"], 1.0, places=9)
        self.assertGreaterEqual(quality["left_tail_coverage"], 0.0)
        self.assertLess(quality["mean_abs_error"], 3.0)
        doc = dict(metadata=dict(start_gameweek=17),
                   tables=dict(team_fixture=team, player_fixture=players,
                               player_gameweek=[dict(player_id=i, gameweek=17) for i in range(1, 5)]))
        payload = build_scenarios(doc, pilots=60, keep=16, seed=3)
        self.assertEqual(payload["schema"], "fpl_data_scenarios_v1")
        self.assertAlmostEqual(sum(s["weight"] for s in payload["scenarios"]), 1.0, places=9)
