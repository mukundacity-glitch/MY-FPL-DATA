import gzip
import json
import unittest
from collections import Counter
from hashlib import sha256
from pathlib import Path

from fpl_vortex_core.adapters.original_freehit_acquisition import run_freehit

ROOT=Path(__file__).resolve().parents[2]


class FreeHitAcquisition(unittest.TestCase):
    def setUp(self):
        source=(ROOT/"fpl_vortex_core/tests/fixtures/independent_archive_4a18831.json.gz").read_bytes()
        self.assertEqual(sha256(source).hexdigest(),"4a18831a1d109ef92b549223c6ef0f06776fa1d0d45b56460041104096d4b707")
        d=json.loads(gzip.decompress(source))
        self.d=d
        self.rows=[]
        for p in d["model"]["predictions"]:
            for w in p["gameweeks"]:
                b=(w.get("minutesEvidence") or {}).get("clubAdjusted") or {}
                self.rows.append(dict(player_id=p["playerId"],gameweek=w["gw"],gameweek_expected_points=w["points"],
                                      expected_minutes=w.get("expectedMinutes"),p_start=b.get("pStart")))
    def evaluate(self,rows):
        d=self.d
        return run_freehit(ROOT,d["bootstrap"]["elements"],d["bootstrap"]["teams"],d["fixtures"],
                     events=d["bootstrap"]["events"],gameweek=15,budget_tenths=1000,weekly_models=rows,news=[],
                     effective_at=d["source_snapshot_at"],evaluated_at=d["generated_at"],completed_gameweeks=14)

    def test_original_solver_legal_and_reconciles_actual_snapshot(self):
        p=self.evaluate(self.rows)
        self.assertEqual(p["chip"],"freehit")
        self.assertEqual(Counter(r["position"] for r in p["squad"]),dict(GK=2,DEF=5,MID=5,FWD=3))
        self.assertLessEqual(max(Counter(r["team_id"] for r in p["squad"]).values()),3)
        self.assertLessEqual(p["total_cost"],100)
        points={r["player_id"]:r["gameweek_expected_points"] for r in self.rows}
        expected=sum(points[r["id"]] for r in p["starting_xi"])+points[p["captain"]["id"]]
        self.assertAlmostEqual(p["captain_adjusted_xpts"],expected)
        self.assertFalse(p["press_conference_status"]["press_available"])

    def test_duplicate_projection_rejected(self):
        with self.assertRaisesRegex(ValueError,"forecast identity"):
            self.evaluate(self.rows+self.rows[:1])
