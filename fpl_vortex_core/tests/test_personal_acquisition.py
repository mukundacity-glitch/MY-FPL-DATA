import unittest
from fpl_vortex_core.decision_engine.acquisition import acquire

class AcquisitionTests(unittest.TestCase):
    def test_personal_selling_budget(self):
        positions=["GK"]*2+["DEF"]*5+["MID"]*5+["FWD"]*3
        market={i:dict(position=p,team_id=(i-1)//3+1,price_tenths=50)
                for i,p in enumerate(positions,1)}
        market[16]=dict(position="MID",team_id=6,price_tenths=51)
        state=dict(squad=[[i,50] for i in range(1,16)],bank_tenths=0)
        scores={i:2.0 for i in market}; scores[16]=10.0
        p={15:scores,16:dict(scores)}
        r=acquire(state,market,p,weeks=[15,16])
        self.assertEqual(r["status"],"feasible")
        self.assertNotIn(16,r["squad"])
        state["bank_tenths"]=1
        r=acquire(state,market,p,weeks=[15,16])
        self.assertEqual(r["status"],"feasible")
        self.assertIn(16,r["squad"])
        self.assertEqual(r["liquidation_cost_tenths"],751)
