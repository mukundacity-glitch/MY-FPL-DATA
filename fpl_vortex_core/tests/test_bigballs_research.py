import unittest
from datetime import datetime, timezone
from fpl_vortex_core.ingestion.bigballs_research import parse_free_statistics


class BigBallsOffline(unittest.TestCase):
    def read(self, t, **kw):
        return parse_free_statistics({"data": {"home": t, "away": None}}, match_id="12",
                                     observed_at=datetime(2026, 1, 1, tzinfo=timezone.utc), **kw)

    def test_counts_not_xg(self):
        rows = self.read({"team_id": "1", "corners": 9, "corner_kicks": 0,
                          "expected_goals": 2}, rights_verified=True)
        self.assertEqual(rows[0]["corner_kicks"], 0)
        self.assertIsNone(rows[0]["total_shots"])
        self.assertNotIn("expected_goals", rows[0])
        self.assertEqual(len(rows), 1)

    def test_bad_values_and_rights(self):
        with self.assertRaises(ValueError):
            self.read({"team_id": "1"})
        for value in (-1, False, "4", None):
            with self.assertRaises(ValueError):
                self.read({"team_id":"1", "total_shots":value}, rights_verified=True)
