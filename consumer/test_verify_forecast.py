import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
from verify_forecast import validate


class ForecastEditionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.now = datetime(2026, 12, 11, tzinfo=timezone.utc)
        self.meta = dict(season="2026-27", start_gameweek=38, through_gameweek=38,
                         calculated_at=self.now.isoformat(),
                         target_deadline=(self.now+timedelta(days=1)).isoformat(),
                         provider_commit="a"*40, official_source_sha256={"bootstrap":"b"*64},
                         selected_math={"player":"incumbent"}, scope="fresh_draft_forecast_no_model_promotion")
        team = dict(fixture_id=1, gameweek=38, home_team_id=1, away_team_id=2,
                    home_win_probability=.4, draw_probability=.3, away_win_probability=.3)
        for side in ("home", "away"):
            team.update({f"attack_fdr_{side}":2, f"defence_fdr_{side}":4,
                         f"overall_fdr_{side}":3, f"{side}_clean_sheet_probability":.3,
                         f"model_lambda_{side}":1.4})
        self.doc = dict(metadata=self.meta, roster=[dict(player_id=1,team_id=1)],
                        decisions=dict(generic_wildcard_draft=dict(status="ready",
                        analysis_gameweeks=[38], independent_weekly_xi_checks=[{}]),
                        generic_free_hit_draft={"squad":[1]}, plans=[{}],
                        chip_timing={"status":"ready"}, projected_effective_ownership={"players":[]},
                        rank_aware_captaincy={"climb":{}}, personal_transfers={"status":"requires_manager_state"}),
                        tables={"player_fixture":[dict(player_id=1, fixture_id=1, gameweek=38,
                            expected_minutes=80, fixture_expected_points=5, analytical_xpts=5,
                            appearance_probability=1.0, start_probability=0.9,
                            sixty_minute_probability=0.85, decision_ready=True)],
                        "player_gameweek":[dict(player_id=1, gameweek=38, coverage="complete",
                            fixture_count=1, expected_minutes=80, analytical_xpts=5, gameweek_expected_points=5)],
                        "player_horizon":[{"player_id":1}], "team_fixture":[team]})

    def write(self):
        raw = json.dumps(self.doc).encode()
        r = {k:self.meta[k] for k in ("season","start_gameweek","through_gameweek",
             "calculated_at","target_deadline","provider_commit","selected_math")}
        r.update(schema_version=1, scope="verified_live_draft_no_consumer_activation",
                 source_sha256=self.meta["official_source_sha256"], forecast_sha256=hashlib.sha256(raw).hexdigest(),
                 rows={k:len(v) for k,v in self.doc["tables"].items()})
        (self.root/"current-predictions.json").write_bytes(raw)
        (self.root/"receipt.json").write_text(json.dumps(r))

    def check(self, **kw):
        return validate(self.root, now=self.now, **kw)

    def test_valid(self):
        self.write()
        self.assertEqual(self.check()["start_gameweek"], 38)

    def test_root_import_finds_freshness(self):
        import subprocess
        import sys
        root = Path(__file__).resolve().parents[1]
        completed = subprocess.run(
            [sys.executable, "-c",
             "from consumer.verify_forecast import validate"],
            cwd=root, check=False, capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stderr)

    def test_stale(self):
        self.meta["calculated_at"] = (self.now-timedelta(hours=13)).isoformat()
        self.write()
        receipt = self.check()
        self.assertTrue(receipt["freshness"]["retained"])
        self.assertEqual(receipt["freshness"]["code"], "STALE_EDITION")
        with self.assertRaisesRegex(ValueError, "Stale"):
            validate(self.root, now=self.now, allow_retain=False)

    def test_retain_stale_until_deadline(self):
        self.meta["calculated_at"] = (self.now-timedelta(hours=13)).isoformat()
        self.write()
        receipt = validate(self.root, now=self.now, allow_retain=True)
        self.assertTrue(receipt["freshness"]["retained"])
        self.assertEqual(receipt["freshness"]["code"], "STALE_EDITION")

    def test_retain_after_deadline_when_newer_edition_missing(self):
        self.write()
        receipt = validate(self.root, now=self.now+timedelta(days=2))
        self.assertTrue(receipt["freshness"]["retained"])
        self.assertEqual(receipt["freshness"]["reason"],
                         "post_deadline_retaining_last_verified_edition")
        with self.assertRaisesRegex(ValueError, "Stale"):
            validate(self.root, now=self.now+timedelta(days=2), allow_retain=False)

    def test_minutes_order_rejected(self):
        self.doc["tables"]["player_fixture"][0]["sixty_minute_probability"] = 0.95
        self.write()
        with self.assertRaisesRegex(ValueError, "ordering"):
            self.check()

    def test_wrong_target(self):
        self.write()
        with self.assertRaisesRegex(ValueError, "Wrong gameweek"):
            self.check(gameweek=37)

    def test_tamper(self):
        self.write()
        with (self.root/"current-predictions.json").open("ab") as f:
            f.write(b" ")
        with self.assertRaisesRegex(ValueError, "Checksum"):
            self.check()

    def test_duplicate(self):
        self.doc["tables"]["player_fixture"] *= 2
        self.write()
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.check()

    def test_weekly_totals(self):
        self.doc["tables"]["player_gameweek"][0]["analytical_xpts"] = 4
        self.write()
        with self.assertRaisesRegex(ValueError, "totals disagree"):
            self.check()

    def test_pending_wildcard(self):
        self.doc["tables"]["player_gameweek"][0]["coverage"] = "pending"
        self.doc["decisions"]["generic_wildcard_draft"]["status"] = "blocked_pending_schedule"
        self.write()
        self.check()

    def test_wrong_fdr(self):
        self.doc["tables"]["team_fixture"][0]["overall_fdr_home"] = 4
        self.write()
        with self.assertRaisesRegex(ValueError, "totals disagree"):
            self.check()


class PlanningInputsTests(unittest.TestCase):
    def setUp(self):
        from estimate_inputs import planning_inputs
        self.case = ForecastEditionTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.case.meta["official_source_sha256"] = {f"event/{i}/live/": "b"*64 for i in range(1, 38)}
        self.case.doc.pop("decisions")
        self.case.doc["tables"]["player_gameweek"][0]["expected_goals"] = .2
        self.read = lambda: planning_inputs(self.case.root, "2026-27", 38, now=self.case.now)

    def test_metrics_without_squads(self):
        import gzip
        self.case.write()
        path = self.case.root / "current-predictions.json"
        path.with_suffix(".json.gz").write_bytes(gzip.compress(path.read_bytes()))
        path.unlink()
        result = self.read()
        self.assertEqual(result["players"][0]["xpts_per_minute"], 5/80)
        self.assertNotIn("decisions", result)
        with self.assertRaises(KeyError):
            validate(self.case.root, now=self.case.now)

    def test_target_leakage(self):
        self.case.meta["official_source_sha256"]["event/38/live/"] = "a"*64
        self.case.write()
        with self.assertRaisesRegex(ValueError, "History"):
            self.read()

    def test_zero_minutes(self):
        for key in ("player_gameweek", "player_fixture"):
            self.case.doc["tables"][key][0]["expected_minutes"] = 0
        self.case.doc["tables"]["player_fixture"][0].update(
            appearance_probability=0.0, start_probability=0.0, sixty_minute_probability=0.0)
        self.case.write()
        self.assertIsNone(self.read()["players"][0]["xpts_per_minute"])
