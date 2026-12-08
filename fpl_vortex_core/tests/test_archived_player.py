"""Synthetic admission and paired-error tests; no model promotion."""
import copy
import unittest
from fpl_vortex_core.benchmark.archived_player import compare_pair


def sample():
    f = dict(schemaVersion=1, source="prospective-only", computedAt="2026-01-01T02:00:00Z",
             retrievedAt="2026-01-01T01:00:00Z", deadlineAt="2026-01-02T00:00:00Z",
             inputId="abc", season="2025/26", targetGw=20, modelVersion="fixture",
             snapshot={"meta": {"stale": False, "upstreamOk": True},
                       "gameweeks": [{"id": 20, "deadlineTime": "2026-01-02T00:00:00Z",
                                      "finished": False, "dataChecked": False}],
                       "players": [{"id": 1, "epNext": 5, "position": "MID"},
                                   {"id": 2, "epNext": 0, "position": "DEF"}]},
             predictions=[{"playerId": 1, "gameweeks": [{"gw": 20, "points": 3, "expectedMinutes": 70}]},
                          {"playerId": 2, "gameweeks": [{"gw": 20, "points": None}]}])
    o = dict(schemaVersion=1, source="official-fpl-event-live", observedAt="2026-01-04T00:00:00Z",
             inputId="abc", season="2025/26", targetGw=20, modelVersion="fixture",
             outcomes=[{"playerId": 1, "points": 2, "minutes": 90}, {"playerId": 2, "points": 0, "minutes": 0}])
    return f, o


class ArchivedPlayerTests(unittest.TestCase):
    def test_matched_only(self):
        f, o = sample()
        r = compare_pair(f, o)
        self.assertEqual((r["matched"], r["missing_prediction"]), (1, 1))
        self.assertEqual((r["model_mae"], r["official_mae"], r["minutes_mae"]), (1, 3, 20))
    def test_future_forecast(self):
        f, o = sample()
        f["computedAt"] = f["deadlineAt"]
        with self.assertRaisesRegex(ValueError, "chronology"):
            compare_pair(f, o)
    def test_outcome_identity(self):
        f, o = sample()
        o["inputId"] = "wrong"
        with self.assertRaisesRegex(ValueError, "identity"):
            compare_pair(f, o)
    def test_duplicate_outcomes(self):
        f, o = sample()
        o["outcomes"].append(copy.deepcopy(o["outcomes"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            compare_pair(f, o)
    def test_zero_prediction_and_baseline(self):
        f, o = sample()
        f["predictions"][1]["gameweeks"][0]["points"] = 0
        r = compare_pair(f, o)
        self.assertEqual((r["matched"], r["model_mae"], r["official_mae"]), (2, .5, 1.5))
    def test_stale_snapshot(self):
        f, o = sample()
        f["snapshot"]["meta"]["stale"] = True
        with self.assertRaisesRegex(ValueError, "Unhealthy"):
            compare_pair(f, o)
