import unittest

from fpl_vortex_core.player_math.minutes_bins import (
    apply_congestion_shift, attach_minutes_bins, bins_coherent, bins_from_flat,
    expected_minutes_from_bins)
from fpl_vortex_core.player_math.points_reconcile import reconcile_from_minutes_bins
from fpl_vortex_core.publishing.hub_enrichment import enrich_fixture_rows


class MinutesBinsTests(unittest.TestCase):
    def test_four_bins_sum_to_one_and_match_event_masses(self):
        row = dict(position="GK", appearance_probability=0.96, start_probability=0.95,
                   sixty_minute_probability=0.94, expected_minutes=86.0,
                   status="a", decision_ready=True)
        attach_minutes_bins(row)
        bins = bins_from_flat(row)
        self.assertTrue(bins_coherent(bins, row["appearance_probability"],
                                      row["sixty_minute_probability"]))
        self.assertAlmostEqual(sum(bins.values()), 1.0, places=12)
        self.assertGreater(bins["90"], bins["60-89"])

    def test_winger_and_knock_keep_more_60_89_mass_than_keeper(self):
        keeper = dict(position="GK", appearance_probability=0.95, start_probability=0.95,
                      sixty_minute_probability=0.94, expected_minutes=88.0, status="a",
                      decision_ready=True)
        winger = dict(position="MID", appearance_probability=0.95, start_probability=0.80,
                      sixty_minute_probability=0.70, expected_minutes=68.0, status="d",
                      chance_of_playing_next_round=75, decision_ready=True)
        attach_minutes_bins(keeper)
        attach_minutes_bins(winger)
        self.assertGreater(keeper["p_min_90"] / keeper["sixty_minute_probability"],
                           winger["p_min_90"] / winger["sixty_minute_probability"])

    def test_congestion_shifts_mass_away_from_90(self):
        row = dict(position="FWD", appearance_probability=0.92, start_probability=0.88,
                   sixty_minute_probability=0.84, expected_minutes=80.0, status="a",
                   decision_ready=True)
        attach_minutes_bins(row)
        before = row["p_min_90"]
        apply_congestion_shift(row, dict(severity=0.45, role_rotation_weight=0.7))
        self.assertLess(row["p_min_90"], before)
        bins = bins_from_flat(row)
        self.assertTrue(bins_coherent(bins, row["appearance_probability"],
                                      row["sixty_minute_probability"]))
        self.assertAlmostEqual(row["expected_minutes"], expected_minutes_from_bins(bins, row), places=9)

    def test_xpts_reconcile_from_bins(self):
        row = dict(position="MID", appearance_probability=0.9, start_probability=0.85,
                   sixty_minute_probability=0.8, expected_minutes=74.0,
                   appearance_points=1.7, goal_points=1.0, assist_points=0.4,
                   clean_sheet_points=0.2, goals_conceded_deduction=0.0, save_points=0.0,
                   penalty_save_points=0.0, defcon_points=0.3, negative_event_deductions=-0.1,
                   bonus_points=0.2, fixture_expected_points=3.7, analytical_xpts=3.7,
                   expected_goals=0.25, expected_assists=0.15, opponent_projected_goals=1.2,
                   decision_ready=True)
        original = dict(row)
        attach_minutes_bins(row)
        reconcile_from_minutes_bins(row, original)
        self.assertTrue(row["xpts_from_minutes_bins"])
        self.assertAlmostEqual(row["appearance_points"],
                               row["appearance_probability"] + row["sixty_minute_probability"])
        self.assertAlmostEqual(row["analytical_xpts"], row["fixture_expected_points"])
        components = [row[k] for k in (
            "appearance_points", "goal_points", "assist_points", "clean_sheet_points",
            "goals_conceded_deduction", "save_points", "penalty_save_points",
            "defcon_points", "negative_event_deductions", "bonus_points")]
        self.assertAlmostEqual(sum(components), row["analytical_xpts"], places=9)
        self.assertIn("xpts_by_minutes_bin", row)

    def test_enrich_writes_bins_on_fixture_rows(self):
        rows = [dict(player_id=1, fixture_id=1, team_id=1, gameweek=17, position="DEF",
                     appearance_probability=0.9, start_probability=0.88,
                     sixty_minute_probability=0.86, expected_minutes=80.0,
                     appearance_points=1.76, goal_points=0.2, assist_points=0.1,
                     clean_sheet_points=0.8, goals_conceded_deduction=-0.2, save_points=0.0,
                     penalty_save_points=0.0, defcon_points=0.4, negative_event_deductions=-0.05,
                     bonus_points=0.1, fixture_expected_points=3.11, analytical_xpts=3.11,
                     expected_goals=0.05, expected_assists=0.04, decision_ready=True)]
        enrich_fixture_rows(rows)
        self.assertIsNotNone(rows[0]["minutes_bins"])
        self.assertAlmostEqual(sum(rows[0]["minutes_bins"].values()), 1.0, places=9)

    def test_reconcile_does_not_leave_start_above_appearance_by_one_ulp(self):
        from fpl_vortex_core.player_math.minutes_bins import finalize_minutes_contract
        from fpl_vortex_core.player_math.points_reconcile import reconcile_from_minutes_bins
        row = dict(position="DEF", appearance_probability=0.9944890469432165,
                   start_probability=0.9944890469432165,
                   sixty_minute_probability=0.9803180247972016, expected_minutes=86.0,
                   appearance_points=1.97, fixture_expected_points=4.0, analytical_xpts=4.0,
                   decision_ready=True, status="a")
        attach_minutes_bins(row)
        apply_congestion_shift(row, dict(severity=0.2, role_rotation_weight=0.4))
        # Recreate the published ULP drift seen after congestion plus bin reconciliation.
        row["appearance_probability"] = 0.9944890469432164
        row["start_probability"] = 0.9944890469432165
        reconcile_from_minutes_bins(row, dict(row))
        finalize_minutes_contract(row)
        self.assertLessEqual(row["sixty_minute_probability"], row["start_probability"] + 1e-12)
        self.assertLessEqual(row["start_probability"], row["appearance_probability"] + 1e-12)
        bins = bins_from_flat(row)
        self.assertTrue(bins_coherent(bins, row["appearance_probability"],
                                      row["sixty_minute_probability"]))
