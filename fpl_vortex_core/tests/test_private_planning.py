import unittest
from fpl_vortex_core.decision_engine.planner import plan_routes
from fpl_vortex_core.decision_engine.rank_scenarios import conditional_top_rank


class PrivatePlanningTests(unittest.TestCase):
    def fixture(self):
        pos=["GK"]*2+["DEF"]*5+["MID"]*5+["FWD"]*3
        market={i:dict(position=p,team_id=(i-1)//3+1,price_tenths=50)
                for i,p in enumerate(pos,1)}
        market[16]=dict(position="MID",team_id=6,price_tenths=50)
        state=dict(season="2026-27",gameweek=19,squad=[[i,50] for i in range(1,16)],
                   bank_tenths=0,free_transfers=1,used_chips=[])
        points={i:2.0 for i in market}
        points[16]=12.0
        return state,market,{19:points,20:dict(points)}

    def test_roll_and_transfer(self):
        s,m,p=self.fixture()
        r=plan_routes(s,m,p,weeks=[19,20],max_transfers=1)
        self.assertTrue(any(not x["steps"][0]["transfers"] and x["steps"][0]["chip"] is None
                            for x in r["routes"]))
        best=r["routes"][0]
        self.assertEqual(len(best["steps"]),2)
        self.assertFalse(r["global_optimality"])
        self.assertTrue(any(t["incoming"]==16 for x in r["routes"]
                            for t in x["steps"][0]["transfers"]))
        self.assertTrue(all(x["steps"][0]["hit_points"]==0 for x in r["routes"]))

    def test_budget_and_horizon(self):
        s,m,p=self.fixture()
        m[16]["price_tenths"]=51
        r=plan_routes(s,m,p,weeks=[19,20])
        self.assertFalse(any(t["incoming"]==16 for x in r["routes"] for st in x["steps"]
                             for t in st["transfers"]))
        with self.assertRaises(ValueError):
            plan_routes(s,m,p,weeks=[20])
        del p[20][1]
        with self.assertRaises(ValueError):
            plan_routes(s,m,p,weeks=[19,20])

    def test_chip_windows_and_free_hit_reversion(self):
        s,m,p=self.fixture()
        s["used_chips"]=[dict(gameweek=18,chip="free_hit")]
        drafts={19:{"free_hit":[list(range(1,8))+list(range(9,17))]},
                20:{"free_hit":[list(range(1,8))+list(range(9,17))]}}
        r=plan_routes(s,m,p,weeks=[19,20],chip_squads=drafts,max_transfers=0)
        self.assertFalse(any(x["steps"][0]["chip"]=="free_hit" for x in r["routes"]))
        self.assertTrue(any(x["steps"][1]["chip"]=="free_hit" for x in r["routes"]))
        for x in r["routes"]:
            if x["steps"][1]["chip"]=="free_hit":
                self.assertEqual(x["steps"][1]["next_free_transfers"],
                                 x["steps"][0]["next_free_transfers"])

    def test_conditional_rank_not_calibrated(self):
        rows=[dict(own_future_net_points=20,target_final_points=110)]*60
        rows += [dict(own_future_net_points=0,target_final_points=110)]*40
        r=conditional_top_rank(current_points=100,target_rank=10000,scenarios=rows)
        self.assertEqual(r["strict_success_fraction"],.6)
        self.assertIsNone(r["calibrated_rank_probability"])
        with self.assertRaises(ValueError):
            conditional_top_rank(current_points=100,target_rank=10000,scenarios=rows[:2])


if __name__=="__main__":
    unittest.main()
