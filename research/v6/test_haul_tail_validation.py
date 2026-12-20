import unittest
from math import fsum
from vortex_math import metrics
from haul_tail_validation import capped_normalize, risk_scores, poisson_2plus, forecast, cluster_bootstrap

def row(mins,starts,pts,xg,xa):
    return dict(minutes=mins,starts=starts,total_points=pts,expected_goals=xg,expected_assists=xa)

class TailModelTests(unittest.TestCase):
    def test_caps_and_prevalence(self):
        out=capped_normalize({1:1,2:2,3:3},{1:.01,2:.04,3:.20},.024)
        self.assertAlmostEqual(fsum(out.values()),.072,places=12)
        self.assertTrue(all(0<=out[k]<=cap for k,cap in {1:.01,2:.04,3:.20}.items()))
    def test_impossible_target_saturates(self):
        self.assertEqual(capped_normalize({1:1,2:2},{1:0,2:.001},.02),{1:0,2:.001})
    def test_no_haul_zero(self):
        self.assertEqual(capped_normalize({1:1},{1:.03},0),{1:0.0})
    def test_invalid_caps(self):
        for risks,caps,base in [({1:0},{1:.01},.1),({1:1},{1:float('nan')},.1),({1:1},{2:.2},.1)]:
            with self.assertRaises(ValueError):capped_normalize(risks,caps,base)
    def test_poisson_monotone(self):
        self.assertEqual(poisson_2plus(0),0)
        self.assertLess(poisson_2plus(.2),poisson_2plus(.4))
    def test_opportunity_and_skill(self):
        strong=[(1,row(90,1,6,.6,.3)),(2,row(90,1,7,.5,.2))]
        weak=[(1,row(0,0,0,0,0)),(2,row(10,0,1,.01,0))]
        pool=strong+weak
        self.assertGreater(risk_scores(strong,pool,3)["attack_linear"],risk_scores(weak,pool,3)["attack_linear"])
    def test_future_rejected(self):
        h=[(1,row(90,1,15,.4,.1))]
        with self.assertRaises(ValueError):risk_scores(h+[(2,h[0][1])],h,2)
        with self.assertRaises(ValueError):forecast({1:h},1)
    def test_mismatched_cohort_fails(self):
        with self.assertRaises(ValueError):cluster_bootstrap([{"candidate":[(.1,True)],"pooled":[(.05,False)]}],"candidate",1)
    def test_canonical_candidate_api(self):
        h={1:[(1,row(90,1,15,.6,.2)),(2,row(90,1,7,.5,.3))],
           2:[(1,row(10,0,1,0,0)),(2,row(0,0,0,0,0))]}
        caps={1:.40,2:.20}
        out=metrics.candidate_haul15(h,caps,3,single_fixture_round=True)
        self.assertAlmostEqual(fsum(out.values()),.5)
        self.assertGreater(out[1],out[2])
        self.assertTrue(all(0<=out[k]<=caps[k] for k in h))
        for bad in (False,None):
            with self.assertRaises(ValueError):metrics.candidate_haul15(h,caps,3,single_fixture_round=bad)
        with self.assertRaises(ValueError):metrics.candidate_haul15(h,{1:.5},3,single_fixture_round=True)
        with self.assertRaises(ValueError):metrics.candidate_haul15(h,caps,2,single_fixture_round=True)
    def test_missing_attack_evidence_rejected(self):
        with self.assertRaises((KeyError,ValueError)):risk_scores([(1,dict(minutes=90,starts=1,total_points=2))],[(1,row(90,1,2,.2,.1))],2)

if __name__=='__main__': unittest.main()
