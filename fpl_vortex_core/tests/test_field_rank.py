import unittest
from fpl_vortex_core.decision_engine.field_rank import simulate, assess_calibration

class FieldRankTests(unittest.TestCase):
    def test_shared_outcomes_and_ties(self):
        positions=["GK"]*2+["DEF"]*5+["MID"]*5+["FWD"]*3
        market={i:dict(position=p,team_id=(i-1)//3+1) for i,p in enumerate(positions,1)}
        step=dict(gameweek=15,xi=[1,3,4,5,8,9,10,11,12,13,14],bench=[2,6,7,15],
                  captain=13,vice=8,chip=None,hit_points=0)
        draw={15:{i:dict(points=2,minutes=90,played=True) for i in market}}
        field=[dict(sample_id="a",current_points=100,steps=[step])]
        r=simulate(own_points=100,routes={"roll":[step]},field=field,market=market,
                   weeks=[15],draws=[draw]*100,target_rank=1)
        self.assertEqual(r["routes"]["roll"]["conditional_strict_success_fraction"],0)
        self.assertEqual(r["routes"]["roll"]["conditional_possible_success_fraction"],1)
        self.assertIsNone(r["calibrated_rank_probability"])
    def test_historical_probability_assessment(self):
        case=dict(case_id="a",forecast_at="2026-10-01T00:00:00Z",
                  target_deadline="2026-10-02T00:00:00Z",
                  settled_at="2026-10-03T00:00:00Z",probability=.75,reached_target=True)
        self.assertEqual(assess_calibration([case])["brier"],.0625)
        with self.assertRaises(ValueError):
            assess_calibration([dict(case,forecast_at=case["settled_at"])])
