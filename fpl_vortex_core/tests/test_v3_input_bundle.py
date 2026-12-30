from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fpl_vortex_core.publishing import v3_input_bundle as bundle


def source():
    return {
        "snapshot_id": "a"*64, "stage": "OFFICIAL_DAY3_ROLE_INPUTS_ONLY", "target_gw": 15,
        "cutoff": "2026-12-09T20:00:00Z", "deadline": "2026-12-12T13:30:00Z",
        "source_sha256": {"bootstrap-static/": "b"*64, "fixtures/": "c"*64},
        "day3_bps": {"season": "2026-27"}, "history_gws": [14], "unknown_role_count": 0,
        "rows": [{"player_id": 10, "player_code": 123, "team_id": 1, "phase10_availability_probability": .75},
                 {"player_id": 20, "player_code": 456, "team_id": 2, "phase10_availability_probability": 1.}],
        "target_fixtures": [{"id": 141, "team_h": 1, "team_a": 2, "kickoff_time": "2026-12-12T15:00:00Z"}],
        "settled_fixtures": [
            {"fixture_id": 131, "gameweek": 14, "home_code": 3, "away_code": 7,
             "kickoff_time": "2026-12-05T15:00:00Z", "home_score": 1, "away_score": 0}
        ],
        "remaining_fixtures": [
            {"id": 141, "event": 15, "team_h": 1, "team_a": 2, "kickoff_time": "2026-12-12T15:00:00Z", "started": False, "finished": False},
            {"id": 142, "event": 17, "team_h": 2, "team_a": 1, "kickoff_time": "2026-12-27T15:00:00Z", "started": False, "finished": False},
        ],
    }


class InputBundleTests(unittest.TestCase):
    def setUp(self):
        self.fake_bps = patch.object(bundle, "evaluate", return_value=(b'{"123":{},"456":{}}', {"input_rows": 2}))
        self.fake_bps.start()
        self.addCleanup(self.fake_bps.stop)
        self.now = datetime(2026, 12, 9, 20, 10, tzinfo=timezone.utc)

    def test_one_verified_capture_not_production(self):
        files, receipt = bundle.assemble(source(), season="2026-27", gameweek=15, now=self.now)
        self.assertEqual(set(files), set(bundle.FILES))
        self.assertEqual(receipt["players"], 2)
        self.assertEqual(receipt["through_gameweek"], 38)
        self.assertEqual(receipt["remaining_confirmed_fixtures"], 2)
        self.assertEqual(receipt["remaining_player_fixture_rows"], 4)
        self.assertFalse(receipt["production_release_enabled"])
        self.assertFalse(receipt["forecast_recomputed"])

    def test_wrong_edition_or_after_deadline_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "requested|Requested"):
            bundle.assemble(source(), season="2026-27", gameweek=16, now=self.now)
        with self.assertRaisesRegex(ValueError, "requested|Requested"):
            bundle.assemble(source(), season="2026-27", gameweek=15,
                            now=datetime(2026, 12, 13, tzinfo=timezone.utc))

    def test_different_roster_and_invalid_fixtures_rejected(self):
        with patch.object(bundle, "evaluate", return_value=(b'{"123":{},"789":{}}', {"input_rows": 2})):
            with self.assertRaisesRegex(ValueError, "different rosters"):
                bundle.assemble(source(), season="2026-27", gameweek=15, now=self.now)
        bad = source()
        bad["target_fixtures"][0]["team_a"] = 199
        with self.assertRaisesRegex(ValueError, "fixture"):
            bundle.assemble(bad, season="2026-27", gameweek=15, now=self.now)

    def test_remaining_fixture_coverage_and_identity(self):
        import json
        data = source()
        data["remaining_fixtures"].append(
            {"id": 143, "event": 17, "team_h": 1, "team_a": 2, "kickoff_time": "2026-12-30T15:00:00Z", "started": False, "finished": False}
        )
        data["remaining_fixtures"].append(
            {"id": 144, "event": None, "team_h": 1, "team_a": 2, "kickoff_time": None, "started": False, "finished": False}
        )
        files, receipt = bundle.assemble(data, season="2026-27", gameweek=15, now=self.now)
        result = json.loads(files["remaining_fixture_inputs.json"])
        self.assertEqual(receipt["remaining_pending_fixtures"], 1)
        self.assertEqual(receipt["remaining_player_fixture_rows"], 6)
        weeks = {(r["team_id"], r["gameweek"]): r for r in result["team_gameweeks"]}
        self.assertEqual(weeks[1, 17]["fixture_ids"], [142, 143])
        self.assertEqual(weeks[1, 16]["coverage"], "pending")
        self.assertEqual(weeks[1, 38]["fixture_ids"], [])
        data["remaining_fixtures"].pop()
        files, _ = bundle.assemble(data, season="2026-27", gameweek=15, now=self.now)
        weeks = {(r["team_id"], r["gameweek"]): r for r in json.loads(files["remaining_fixture_inputs.json"])["team_gameweeks"]}
        self.assertEqual(weeks[1, 16]["coverage"], "blank")
        data["remaining_fixtures"].append(data["remaining_fixtures"][0].copy())
        with self.assertRaisesRegex(ValueError, "duplicate"):
            bundle.assemble(data, season="2026-27", gameweek=15, now=self.now)

    def test_auto_edition_is_derived_from_the_single_capture(self):
        from unittest.mock import Mock
        actual = bundle.assemble
        def frozen(src, *, season, gameweek):
            self.assertEqual((season, gameweek), ("2026-27", 15))
            return actual(src, season=season, gameweek=gameweek, now=self.now)
        readback = bundle.verify
        def verified(path, *, season, gameweek):
            return readback(path, season=season, gameweek=gameweek, now=self.now)
        capture = Mock(return_value=source())
        with tempfile.TemporaryDirectory() as temp, patch.object(bundle, "assemble", side_effect=frozen), patch.object(bundle, "verify", side_effect=verified):
            with self.assertRaisesRegex(ValueError, "both"):
                bundle.generate(Path(temp) / "invalid", season="2026-27", capture=capture)
            capture.assert_not_called()
            report = bundle.generate(Path(temp) / "auto", capture=capture)
            self.assertEqual((report["season"], report["gameweek"]), ("2026-27", 15))
            capture.assert_called_once()

    def test_atomic_output_and_hash_validation(self):
        from unittest.mock import Mock
        actual = bundle.assemble
        def frozen(src, *, season, gameweek):
            return actual(src, season=season, gameweek=gameweek, now=self.now)
        capture = Mock(return_value=source())
        readback = bundle.verify
        def verified(path, *, season, gameweek):
            return readback(path, season=season, gameweek=gameweek, now=self.now)
        with tempfile.TemporaryDirectory() as temp, patch.object(bundle, "assemble", side_effect=frozen), \
                patch.object(bundle, "verify", side_effect=verified):
            dest = Path(temp) / "snapshot"
            report = bundle.generate(dest, season="2026-27", gameweek=15, capture=capture)
            capture.assert_called_once_with(include_recent_minutes=True, include_bps_history=True,
                                            include_phase10_availability=True)
            self.assertEqual(report, bundle.verify(dest, season="2026-27", gameweek=15))
            with self.assertRaisesRegex(ValueError, "new snapshot"):
                bundle.generate(dest, season="2026-27", gameweek=15, capture=capture)
            with self.assertRaisesRegex(ValueError, "Stale"):
                readback(dest, season="2026-27", gameweek=15, now=datetime(2026, 12, 9, 21, tzinfo=timezone.utc))
            (dest/"players.json").write_text("[]")
            with self.assertRaisesRegex(ValueError, "changed"):
                bundle.verify(dest, season="2026-27", gameweek=15)
