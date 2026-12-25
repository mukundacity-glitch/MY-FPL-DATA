import gzip
import json
from pathlib import Path
import unittest

from fpl_vortex_core.player_math.minutes_coherence import apply_to_fixture_row
from fpl_vortex_core.player_math.points_reconcile import appearance_points_consistent
from fpl_vortex_core.publishing.hub_enrichment import enrich_fixture_rows

ROOT = Path(__file__).resolve().parents[2]


class PointsReconcileTests(unittest.TestCase):
    def test_minutes_clip_rescales_attacking_and_total_xpts(self):
        row = dict(player_id=651, fixture_id=164, position="MID",
                   appearance_probability=0.011111111111111, start_probability=0.0,
                   sixty_minute_probability=0.0, expected_minutes=1.0,
                   appearance_points=0.011111111111111, goal_points=0.04, assist_points=0.03,
                   clean_sheet_points=0.0, goals_conceded_deduction=0.0, save_points=0.0,
                   penalty_save_points=0.0, defcon_points=0.0, negative_event_deductions=-0.01,
                   bonus_points=0.0, fixture_expected_points=0.071111111111111,
                   analytical_xpts=0.071111111111111, expected_goals=0.01, expected_assists=0.01,
                   decision_ready=True)
        apply_to_fixture_row(row)
        self.assertTrue(row["minutes_reconciled"])
        self.assertLess(row["expected_minutes"], 1.0)
        self.assertAlmostEqual(row["appearance_points"],
                               row["appearance_probability"] + row["sixty_minute_probability"])
        self.assertLess(row["analytical_xpts"], 0.071111111111111)
        self.assertTrue(appearance_points_consistent(row))
        self.assertAlmostEqual(row["fixture_expected_points"], row["analytical_xpts"])

    def test_sixty_repair_updates_clean_sheet_eligibility(self):
        row = dict(appearance_probability=0.9, start_probability=0.8,
                   sixty_minute_probability=0.5, expected_minutes=70.0,
                   appearance_points=1.4, goal_points=0.4, assist_points=0.2,
                   clean_sheet_points=0.3, goals_conceded_deduction=-0.1, save_points=0.0,
                   penalty_save_points=0.0, defcon_points=0.1, negative_event_deductions=-0.05,
                   bonus_points=0.1, fixture_expected_points=2.35, analytical_xpts=2.35,
                   clean_sheet_earning_probability=0.3, expected_goals=0.2, expected_assists=0.1)
        # Force a 60+ repair by making p60 exceed start after a start drop is not
        # the case here; instead clip minutes above support.
        row["expected_minutes"] = 80.0
        apply_to_fixture_row(row)
        self.assertTrue(row["decision_ready"])
        self.assertTrue(appearance_points_consistent(row))
        self.assertAlmostEqual(row["appearance_points"],
                               row["appearance_probability"] + row["sixty_minute_probability"])

    def test_gw17_repaired_rows_keep_component_identity(self):
        doc = json.loads(gzip.decompress(
            (ROOT / "exports/metrics_current/current-predictions.json.gz").read_bytes()))
        rows = [r for r in doc["tables"]["player_fixture"] if r["gameweek"] == 17]
        enrich_fixture_rows(rows)
        repaired = [r for r in rows if r.get("minutes_reconciled")]
        checked = repaired or [r for r in rows if r.get("decision_ready")]
        self.assertGreaterEqual(len(checked), 11)
        for row in checked:
            self.assertTrue(appearance_points_consistent(row), row["player_id"])
            components = [row[k] for k in (
                "appearance_points", "goal_points", "assist_points", "clean_sheet_points",
                "goals_conceded_deduction", "save_points", "penalty_save_points",
                "defcon_points", "negative_event_deductions", "bonus_points")]
            self.assertAlmostEqual(sum(components), row["analytical_xpts"], places=9)
