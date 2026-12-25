import unittest

from fpl_vortex_core.decision_engine.live_ownership import project_effective_ownership
from fpl_vortex_core.team_math.optional_market_blend import (
    blend_team_fixture, maybe_blend_team_table)


class OptionalMarketAndEoTests(unittest.TestCase):
    def test_offline_market_hook_leaves_team_rows_unchanged(self):
        row = dict(fixture_id=1, model_lambda_home=1.4, model_lambda_away=1.1)
        blended, receipt = maybe_blend_team_table([row])
        self.assertEqual(receipt["market_odds_status"], "not_used")
        self.assertEqual(blended[0]["model_lambda_home"], 1.4)
        self.assertEqual(blended[0]["market_odds_status"], "not_used")

    def test_optional_blend_moves_lambdas_only_when_supplied(self):
        row = dict(fixture_id=1, model_lambda_home=1.0, model_lambda_away=1.0)
        out = blend_team_fixture(row, dict(implied_lambda_home=2.0, implied_lambda_away=0.5),
                                 weight=0.5)
        self.assertAlmostEqual(out["model_lambda_home"], 1.5)
        self.assertAlmostEqual(out["model_lambda_away"], 0.75)
        self.assertEqual(out["market_odds_status"], "optional_blend")

    def test_rank_tier_sample_overrides_curve_and_offline_falls_back(self):
        roster = [dict(player_id=1, ownership_percent=40.0),
                  dict(player_id=2, ownership_percent=4.0)]
        weekly = [dict(player_id=1, gameweek=17, coverage="complete", analytical_xpts=6.0,
                       start_any_probability=0.9, decision_ready=True),
                  dict(player_id=2, gameweek=17, coverage="complete", analytical_xpts=5.0,
                       start_any_probability=0.8, decision_ready=True)]
        offline = project_effective_ownership(roster, weekly, 17)
        self.assertEqual(offline["scope"], "projected_live_eo")
        self.assertEqual(offline["fallback"], "ownership_curve")
        observed = project_effective_ownership(
            roster, weekly, 17,
            samples=dict(tier="top_10k", sample_size=100,
                         players=[dict(player_id=1, effective_ownership_percent=88.0),
                                  dict(player_id=2, effective_ownership_percent=12.0)]))
        self.assertEqual(observed["scope"], "observed_rank_tier")
        one = next(r for r in observed["players"] if r["player_id"] == 1)
        self.assertEqual(one["projected_effective_ownership_percent"], 88.0)
        self.assertEqual(one["eo_source"], "top_10k")
