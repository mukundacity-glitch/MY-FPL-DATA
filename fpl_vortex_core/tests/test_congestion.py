import unittest

from fpl_vortex_core.player_math.congestion import (
    fixture_congestion_index, load_external_schedule, team_congestion)
from fpl_vortex_core.player_math.minutes_bins import apply_congestion_shift, attach_minutes_bins


class CongestionTests(unittest.TestCase):
    def test_empty_schedule_is_offline_fallback(self):
        schedule = load_external_schedule(path="/tmp/does-not-exist-fpl-schedule.json")
        self.assertEqual(schedule["status"], "empty_offline_fallback")
        self.assertEqual(schedule["matches"], [])

    def test_short_rest_and_ucl_raise_severity(self):
        fixtures = [
            dict(fixture_id=1, kickoff_time="2026-12-20T15:00:00+00:00",
                 home_team_id=1, away_team_id=2),
            dict(fixture_id=2, kickoff_time="2026-12-23T20:00:00+00:00",
                 home_team_id=1, away_team_id=3),
        ]
        schedule = dict(status="verified_schedule", loaded=True, manager_rotation={},
                        international_breaks=[],
                        matches=[dict(team_id=1, kickoff_time="2026-12-22T20:00:00+00:00",
                                      competition="UCL", venue="away", travel=True)])
        index = fixture_congestion_index(fixtures, schedule)
        congested = index[(1, 2)]
        self.assertIn("short_rest", congested["congestion_flags"])
        self.assertIn("ucl_midweek", congested["congestion_flags"])
        self.assertIn("away_travel", congested["congestion_flags"])
        self.assertLess(congested["congestion_factor"], 1.0)
        rested = team_congestion(2, "2026-12-20T15:00:00+00:00",
                                 pl_calendar={2: []}, schedule=schedule)
        self.assertGreaterEqual(rested["congestion_factor"], congested["congestion_factor"])

    def test_international_break_flag_and_minutes_shift(self):
        schedule = dict(status="verified_schedule", loaded=True, manager_rotation={"1": 1.2},
                        matches=[],
                        international_breaks=[dict(start="2026-11-09T00:00:00+00:00",
                                                   end="2026-11-18T00:00:00+00:00",
                                                   name="FIFA")])
        context = team_congestion(
            1, "2026-11-21T15:00:00+00:00",
            pl_calendar={1: [dict(kickoff=__import__("datetime").datetime.fromisoformat(
                "2026-11-08T15:00:00+00:00"), fixture_id=9, venue="home",
                competition="PL", travel=False)]},
            schedule=schedule)
        self.assertIn("post_international_break", context["congestion_flags"])
        row = dict(position="MID", appearance_probability=0.9, start_probability=0.85,
                   sixty_minute_probability=0.8, expected_minutes=74.0, status="a",
                   decision_ready=True)
        attach_minutes_bins(row)
        before = row["p_min_90"]
        apply_congestion_shift(row, dict(context, role_rotation_weight=0.62))
        self.assertLessEqual(row["p_min_90"], before)

    def test_fixture_rest_days_fill_missing_horizon_gap(self):
        from fpl_vortex_core.publishing.hub_enrichment import enrich_fixture_rows
        rows = [dict(player_id=1, fixture_id=2, team_id=1, gameweek=17, position="MID",
                     appearance_probability=0.9, start_probability=0.85,
                     sixty_minute_probability=0.8, expected_minutes=74.0,
                     fixture_rest_days=3.0, appearance_points=1.7, goal_points=0.4,
                     assist_points=0.2, clean_sheet_points=0.1, goals_conceded_deduction=0.0,
                     save_points=0.0, penalty_save_points=0.0, defcon_points=0.2,
                     negative_event_deductions=-0.05, bonus_points=0.1,
                     fixture_expected_points=2.65, analytical_xpts=2.65,
                     expected_goals=0.2, expected_assists=0.1, decision_ready=True)]
        index = {(1, 2): dict(rest_days=None, congestion_factor=1.0, severity=0.0,
                              congestion_flags=["external_schedule_empty"])}
        enrich_fixture_rows(rows, congestion_index=index)
        self.assertEqual(rows[0]["rest_days"], 3.0)
        self.assertIn("short_rest", rows[0]["congestion_flags"])
        self.assertLess(rows[0]["congestion_factor"], 1.0)
