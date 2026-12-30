import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from fpl_vortex_core.publishing.day1_archived_horizons import export, _forecast_stats, aggregate, _load

class Day1ArchivedHorizonsTests(unittest.TestCase):
    def test_assists_are_original_scoring_mean_not_per90_xa(self):
        raw=dict(fixture_expected_points=4.5,expected_minutes=63,expected_nonpenalty_goals=.15,
                 expected_penalty_goals=.09,assist_points=.75)
        f=_forecast_stats(raw)
        self.assertAlmostEqual(f["expected_goals"],.24)
        self.assertAlmostEqual(f["expected_assists"],.25)
        with self.assertRaisesRegex(ValueError,"projected minutes"):
            _forecast_stats({**raw,"expected_minutes":95})

    def test_recovered_archive_long_windows_have_no_imputed_rows(self):
        if not (root:=os.environ.get("FPL_DAY1_V22_SOURCE_DIR")):
            self.skipTest("requires privately materialized authorized Dec7 source")
        with TemporaryDirectory() as d:
            out=export(root,d)
            self.assertEqual(out["available_by_window"],{str(n):636 for n in (1,3,5,6,8)})
            self.assertEqual(out["rows"],3395)
            self.assertFalse(out["optimization_eligibility_verified"])
            rows=json.loads((Path(d)/out["json_sha256"]/"horizons.json").read_bytes())["rows"]
            wanted=next(r for r in rows if r["requested_gameweeks"]==8 and r["analytical_xpts"] is not None)
            frozen=_load(root,"player_fixture_forecast")
            actual=[r for r in frozen if r["player_id"]==wanted["player_id"] and 15<=r["gameweek"]<=22]
            self.assertEqual(wanted["fixture_count"],len(actual))
            self.assertAlmostEqual(wanted["analytical_xpts"],sum(r["fixture_expected_points"] for r in actual))
            blocked=[r for r in rows if r["status"]=="blocked_missing_role_evidence"]
            self.assertEqual(len(blocked),215)
            self.assertTrue(all(r["analytical_xpts"] is None for r in blocked))

    def test_original_calendar_pin_rejects_mutation(self):
        if not (root:=os.environ.get("FPL_DAY1_V22_SOURCE_DIR")):
            self.skipTest("requires privately materialized authorized Dec7 source")
        m,f,r=(_load(root,n) for n in ("manifest","phase10_player_features","player_fixture_forecast"))
        dates=json.loads((Path(root)/"fixtures_raw.json").read_bytes())
        dates[0]["kickoff_time"]="2026-07-01T00:00:00Z"
        with self.assertRaisesRegex(ValueError,"timetable"):
            aggregate(m,f,r,dates)
