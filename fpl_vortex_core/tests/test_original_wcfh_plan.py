from collections import Counter
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import gzip
import json
import unittest
from fpl_vortex_core.adapters.original_wcfh_plan import evaluate_static_squad

ROOT = Path(__file__).resolve().parents[2]


class WCFHPlan(unittest.TestCase):
    def setUp(self):
        raw = (ROOT / "fpl_vortex_core/tests/fixtures/independent_archive_4a18831.json.gz").read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), "4a18831a1d109ef92b549223c6ef0f06776fa1d0d45b56460041104096d4b707")
        d = json.loads(gzip.decompress(raw))
        # Independently frozen research optimizer lineup, not an actual manager's squad.
        ids = {4,112,115,124,183,249,277,290,366,379,411,453,496,504,572}
        self.s = [dict(player_id=x["id"], team_id=x["team"], position=("GK","DEF","MID","FWD")[x["element_type"]-1],
                       price_tenths=x["now_cost"]) for x in d["bootstrap"]["elements"] if x["id"] in ids]
        self.f = [dict(player_id=x["playerId"], gameweek=y["gw"], gameweek_expected_points=y["points"])
                  for x in d["model"]["predictions"] if x["playerId"] in ids for y in x["gameweeks"]]

    def oracle(self, scores):
        best = -1e5
        for team in combinations(self.s, 11):
            roles = Counter(p["position"] for p in team)
            if roles["GK"] != 1 or roles["DEF"] < 3 or roles["MID"] < 2 or roles["FWD"] < 1:
                continue
            pts = [scores[p["player_id"]] for p in team]
            best = max(best, sum(pts) + max(pts))
        return best

    def test_archived_original_and_exhaustive_gw15(self):
        result = evaluate_static_squad(ROOT, self.s, [15], self.f)[0]
        self.assertAlmostEqual(result["xi_plus_captain_xpts"], self.oracle({r["player_id"]:r["gameweek_expected_points"] for r in self.f}))
        self.assertAlmostEqual(result["xi_plus_captain_xpts"], 59.68)
        self.assertEqual((result["formation"], result["captain"], result["vice"]), ("4-4-2",115,411))
        self.assertEqual(len(result["bench"]), 4)

    def test_multigw_counterfactual_and_freehit_override(self):
        other = [dict(r, gameweek=16,gameweek_expected_points=-r["gameweek_expected_points"]) for r in self.f]
        a,b = evaluate_static_squad(ROOT,self.s,[15,16],self.f+other)
        self.assertAlmostEqual(b["xi_plus_captain_xpts"],self.oracle({r["player_id"]:r["gameweek_expected_points"] for r in other}))
        self.assertNotEqual(set(a["xi"]),set(b["xi"]))
        override = evaluate_static_squad(ROOT,self.s,[15],self.f,freehit_xi=b["xi"])[0]
        self.assertEqual(set(override["xi"]),set(b["xi"]))
        self.assertLess(override["xi_plus_captain_xpts"],a["xi_plus_captain_xpts"])

    def test_missing_duplicate_and_illegal_fail(self):
        for values in [self.f[:-1], self.f+self.f[:1]]:
            with self.assertRaises(ValueError):
                evaluate_static_squad(ROOT,self.s,[15],values)
        with self.assertRaises(ValueError):
            evaluate_static_squad(ROOT,self.s,[15],self.f,budget_tenths=989)
