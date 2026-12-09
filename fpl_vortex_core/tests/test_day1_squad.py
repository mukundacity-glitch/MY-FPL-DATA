import ast
from collections import Counter
from itertools import combinations
from pathlib import Path
from unittest import TestCase
from fpl_vortex_core.adapters.day1_squad import evaluate


def squad_fixture():
    return [dict(player_id=i, position=p, team_id=i % 7+1, selling_price=5,
                 final_gameweek_xpts=float(i), next_3_xpts=i * 3., next_5_xpts=i * 5.,
                 phase11_weighted_horizon_xpts=2.*i,overall_selected_by_percent=8.)
            for i,p in enumerate(["GK"]*2+["DEF"]*5+["MID"]*5+["FWD"]*3,1)]


class TestSquad(TestCase):
    def test_legal_eleven_versus_independent_formation_oracle(self):
        squad = squad_fixture()
        actual = evaluate(squad, [], bank=0.,gameweek_weights={15:1.,16:1.})
        def legal(rows):
            n=Counter(r["position"] for r in rows)
            return n["GK"]==1 and 3<=n["DEF"]<=5 and 2<=n["MID"]<=5 and 1<=n["FWD"]<=3
        best=max((r for r in combinations(squad,11) if legal(r)),key=lambda r:sum(x["final_gameweek_xpts"] for x in r))
        self.assertEqual(set(actual["xi"]),{r["player_id"] for r in best})
        self.assertEqual((actual["captain"],actual["vice"],actual["differential"]),(15,14,15))
        self.assertEqual(actual["bench"][-1],1)
        self.assertEqual(actual["single_free_transfers"],[])

    def test_transfer_gain_and_boundaries(self):
        squad=squad_fixture()
        new=dict(squad[-1], player_id=22,team_id=10,price=6.,decision_pool_ready=True,final_gameweek_xpts=20.,
                 phase11_weighted_horizon_xpts=32., next_3_xpts=36., next_5_xpts=40.)
        scores=evaluate(squad,[new],bank=1.,gameweek_weights={15:1.,16:1.})["single_free_transfers"]
        self.assertEqual([x["out_player_id"] for x in scores],[13,14,15])
        for x in scores:
            i=x["out_player_id"]
            self.assertAlmostEqual(x["decision_utility"],.65*(20-i)+.35*(16-i))
            self.assertFalse(x["actionable"])
            self.assertAlmostEqual(x["bank_after"],0.)
        self.assertFalse(evaluate(squad,[new],bank=.9,gameweek_weights={15:1.})["single_free_transfers"])

    def test_original_source_structure_and_duplicate_guard(self):
        root=Path(__file__).resolve().parents[2]
        orig=ast.parse((root/"legacy_benchmarks/v1/youtube/1_final_day1.py").read_bytes())
        new=ast.parse((root/"fpl_vortex_core/src/fpl_vortex_core/adapters/day1_squad.py").read_bytes())
        originals=set(map(ast.dump,orig.body))
        for f in [i for i in new.body if isinstance(i,ast.FunctionDef) and i.name.startswith("_vx_")]:
            self.assertIn(ast.dump(f),originals)
        function=next(i for i in new.body if isinstance(i,ast.FunctionDef) and i.name=="evaluate")
        stmts=function.body
        start=next(i for i,n in enumerate(stmts) if isinstance(n,ast.Assign) and ast.unparse(n.targets[0])=="phase11_recommended_lineup")
        for node in stmts[start:-1]:
            self.assertIn(ast.dump(node),originals)
        squad=squad_fixture()
        squad[1]["player_id"]=1
        with self.assertRaises(ValueError):
            evaluate(squad,[],bank=0.,gameweek_weights={15:1.})
