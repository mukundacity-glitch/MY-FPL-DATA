import os
from pathlib import Path
import unittest
from fpl_vortex_core.adapters.master_five_week_lineups import evaluate, _lineup_oracle

ROOT=Path(__file__).resolve().parents[2]
PIN="ea913962244a154341f6c216dde7ddd8b2af9f1dd69f56f610354e52af1682ad"
ROSTER=ROOT/"independent_data/archive/latest.json.gz"

class FiveWeekLineupTests(unittest.TestCase):
    def test_all_five_genuine_forecast_rounds_reproduce_under_independent_oracle(self):
        if not (path:=os.environ.get("FPL_MASTER_PHASE1_BUNDLE")):
            self.skipTest("needs privately materialized original Master forecast bundle")
        r=evaluate(ROOT,path,expected_sha256=PIN,roster=ROSTER)
        self.assertEqual([w["gameweek"] for w in r["weeks"]],list(range(15,20)))
        self.assertAlmostEqual(r["expected_total"],330.55116849699306)
        self.assertFalse(r["model_promotion_allowed"])
        for row in r["weeks"]:
            self.assertEqual(len(row["xi"]),11)
            self.assertIn(row["captain"],row["xi"])

    def test_lineup_oracle_applies_formation_and_captain(self):
        roles=["GK"]*2+["DEF"]*5+["MID"]*5+["FWD"]*3
        squad=[dict(player_id=i+1,position=p) for i,p in enumerate(roles)]
        self.assertEqual(_lineup_oracle(squad,{r["player_id"]:-1 for r in squad}),-12)
