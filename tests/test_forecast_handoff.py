from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from forecast_handoff import (audit, canonical, CORE_FILES, DECISION_FILES, DECISION_MODEL,
                              digest, export_handoff, instant, MODEL, parse)


class HandoffTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "raw"
        self.root.mkdir()
        self.out = Path(self.tmp.name) / "handoff"
        self.opts = dict(season="2026-27", gameweek=15, deadline=instant("2026-12-12T13:30:00Z"),
                         now=instant("2026-12-08T12:00:00Z"))
        self.header = {"snapshot_id": "gw15", "schema_version": 12, "season": "2026-27",
                       "gameweek": 15, "forecast_timestamp": "2026-12-08T08:50:00Z",
                       "deadline_time": "2026-12-12T13:30:00Z", "immutable_forecast_package": True,
                       "is_pre_deadline": True, "phase_versions": {"phase10": MODEL, "phase11": DECISION_MODEL},
                       "production_flags": {"phase7_validation_evidence_ready": False,
                                            "phase10_decision_release_ready": False,
                                            "phase11_actionable": False,
                                            "phase11_output_mode": "RESEARCH_ONLY_NOT_ACTIONABLE"},
                       "contents": list(CORE_FILES + DECISION_FILES)}
        self.write_manifest()
        match = {"fixture_id": 1, "gameweek": 15, "home_team_id": 1, "away_team_id": 2}
        self.put(CORE_FILES[0], [{"fixture_id": 1, "gameweek": 15, "team_id": 1, "player_id": 1,
                                  "expected_minutes": 80, "fixture_expected_points": 5.1, "model_version": MODEL}])
        self.put(CORE_FILES[1], [{"gameweek": 15, "player_id": 1, "expected_minutes": 80,
                                  "gameweek_expected_points": 5.1, "fixture_count": 1}])
        self.put(CORE_FILES[2], [{"player_id": 1}])
        for n in CORE_FILES[3:]:
            self.put(n, [match])
        for n in DECISION_FILES:
            self.put(n, {"gameweek": 15, "schema_version": 11, "phase11_version": DECISION_MODEL, "actionable": False})

    def put(self, name, value):
        (self.root / name).write_bytes(canonical(value))

    def write_manifest(self):
        self.put("manifest.json", dict(self.header, package_sha256=digest(canonical(self.header))))

    def test_research_receipt_does_not_export_picks(self):
        result = export_handoff(self.root, self.out, **self.opts)
        self.assertIn("phase10_decision_release_ready_not_open", result["reasons"])
        self.assertEqual(result["player_fixture_rows"], 1)
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["handoff-receipt.json"])
        self.assertFalse(result["production_release_enabled"])

    def test_aligned_fixture_minutes_and_points(self):
        f = self.root / CORE_FILES[1]
        a = parse(f.read_bytes())
        a[0]["expected_minutes"] = 81
        self.put(CORE_FILES[1], a)
        with self.assertRaisesRegex(ValueError, "expected_minutes"):
            audit(self.root, **self.opts)

    def test_wrong_gameweek(self):
        with self.assertRaisesRegex(ValueError, "official target"):
            audit(self.root, **(self.opts | {"gameweek": 16}))

    def test_expired_forecast(self):
        with self.assertRaisesRegex(ValueError, "stale"):
            audit(self.root, **(self.opts | {"now": instant("2026-12-09T13:30:00Z")}))

    def test_missing_decisions(self):
        (self.root / DECISION_FILES[0]).unlink()
        with self.assertRaises(FileNotFoundError):
            audit(self.root, **self.opts)

    def test_changed_manifest(self):
        m = parse((self.root / "manifest.json").read_bytes())
        m["production_flags"]["phase11_actionable"] = True
        self.put("manifest.json", m)
        with self.assertRaisesRegex(ValueError, "checksum"):
            audit(self.root, **self.opts)

    def test_false_actionability_rejected_even_when_manifest_open(self):
        p = deepcopy(self.header["production_flags"])
        p.update(dict.fromkeys(("phase7_validation_evidence_ready", "phase10_decision_release_ready",
                               "phase11_actionable"), True))
        p["phase11_output_mode"] = "ACTIONABLE_VALIDATED_MODEL"
        self.header["production_flags"] = p
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "conflicts"):
            audit(self.root, **self.opts)

    def test_validated_squad_only_creates_a_private_candidate(self):
        flags = self.header["production_flags"]
        flags.update(dict.fromkeys(("phase7_validation_evidence_ready",
                                    "phase10_decision_release_ready", "phase11_actionable"), True))
        flags["phase11_output_mode"] = "ACTIONABLE_VALIDATED_MODEL"
        self.write_manifest()
        pos = ["GK"] + ["DEF"] * 4 + ["MID"] * 4 + ["FWD"] * 2 + ["GK", "DEF", "MID", "FWD"]
        squad = [{"player_id": i, "position": p} for i, p in enumerate(pos, 1)]
        matches = [{"fixture_id": 1 + i, "gameweek": 15, "home_team_id": 1 + 2*i,
                    "away_team_id": 2 + 2*i} for i in range(3)]
        for n in CORE_FILES[3:]:
            self.put(n, matches)
        teams = [(i-1)//3 + 1 for i in range(1, 16)]
        self.put(CORE_FILES[0], [{"player_id": i, "fixture_id": (team+1)//2, "team_id": team,
                                 "gameweek": 15, "expected_minutes": 80, "fixture_expected_points": 5.1,
                                 "model_version": MODEL} for i, team in enumerate(teams, 1)])
        self.put(CORE_FILES[1], [{"player_id": i, "gameweek": 15, "team_id": team,
                                 "expected_minutes": 80, "gameweek_expected_points": 5.1,
                                 "fixture_count": 1} for i, team in enumerate(teams, 1)])
        self.put(CORE_FILES[2], [{"player_id": i} for i in range(1, 16)])
        payload = dict(gameweek=15, schema_version=11, phase11_version=DECISION_MODEL,
                       actionable=True, upstream_phase10_released=True, before_deadline=True,
                       squad_state_fresh=True, output_mode="ACTIONABLE_VALIDATED_MODEL",
                       recommended_lineup=squad[:11], bench_order=squad[11:])
        for n in DECISION_FILES:
            self.put(n, payload)
        result = export_handoff(self.root, self.out, **self.opts)
        self.assertEqual(result["status"], "canonical_output_checks_passed")
        self.assertFalse(result["production_release_enabled"])
        self.assertEqual(len(list(self.out.iterdir())), 10)

    def test_no_overwrite(self):
        export_handoff(self.root, self.out, **self.opts)
        with self.assertRaisesRegex(ValueError, "new private"):
            export_handoff(self.root, self.out, **self.opts)


if __name__ == "__main__":
    unittest.main()
