import unittest

try:
    from .accuracy_ledger import score, score_crps, score_minutes_bins, score_team_markets
except ImportError:
    from accuracy_ledger import score, score_crps, score_minutes_bins, score_team_markets


class LedgerTests(unittest.TestCase):
    def test_errors_and_bias(self):
        result = score([("MID", 5.0, 90, 2.0, 7, 90), ("DEF", 4.0, 60, 3.0, 1, 0)])
        self.assertEqual(result["points_mae"], 2.5)
        self.assertEqual(result["baseline_points_mae"], 3.5)
        self.assertEqual(result["minutes_mae"], 30)
        self.assertEqual(result["position_bias"], {"DEF": 3.0, "MID": -2.0})

    def test_minutes_bin_brier_and_log_loss(self):
        scored = score_minutes_bins([
            ({"0": 0.0, "1-59": 0.0, "60-89": 0.0, "90": 1.0}, 90),
            ({"0": 1.0, "1-59": 0.0, "60-89": 0.0, "90": 0.0}, 0),
        ])
        self.assertEqual(scored["status"], "scored")
        self.assertEqual(scored["brier"], 0.0)
        self.assertEqual(scored["log_loss"], 0.0)
        missing = score_minutes_bins([])
        self.assertEqual(missing["status"], "unavailable")
        self.assertIsNone(missing["brier"])

    def test_crps_and_team_log_loss(self):
        crps = score_crps([(5.0, 2.0, 5.0), (2.0, 1.0, 2.0)])
        self.assertEqual(crps["status"], "scored")
        self.assertGreaterEqual(crps["crps"], 0.0)
        missing = score_crps([])
        self.assertEqual(missing["status"], "unavailable")
        teams = score_team_markets(
            [dict(fixture_id=1, model_lambda_home=1.4, model_lambda_away=1.1,
                  home_clean_sheet_probability=0.3, away_clean_sheet_probability=0.25)],
            [dict(id=1, team_h_score=1, team_a_score=0)])
        self.assertEqual(teams["status"], "scored")
        self.assertGreater(teams["goal_log_loss"], 0.0)
        self.assertGreater(teams["clean_sheet_log_loss"], 0.0)


if __name__ == "__main__":
    unittest.main()
