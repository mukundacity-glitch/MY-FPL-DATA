import unittest
from rolling_probability_baseline import distribution, score_dist, score_binary, load_rounds

class TestRollingProbabilityBaseline(unittest.TestCase):
    def setUp(self):
        self.history=[(1,dict(starts=1,total_points=10)),(2,dict(starts=0,total_points=0))]
        self.pool=self.history+[(1,dict(starts=0,total_points=-1)),(2,dict(starts=1,total_points=15))]
    def test_distribution_contract(self):
        start, pmf=distribution(self.history,self.pool,3)
        self.assertTrue(0<=start<=1)
        self.assertAlmostEqual(sum(pmf.values()),1)
        self.assertLessEqual(sum(p for v,p in pmf.items() if v>=15),sum(p for v,p in pmf.items() if v>=10))
    def test_future_rejected(self):
        with self.assertRaisesRegex(ValueError,"Future outcome"):
            distribution(self.history+[(3,dict(starts=1,total_points=30))],self.pool,3)
        with self.assertRaisesRegex(ValueError,"Future outcome"):
            distribution(self.history,self.pool+[(3,dict(starts=1,total_points=30))],3)
    def test_crps(self):
        self.assertEqual(score_dist({2:1.0},2),(0.0, True))
        self.assertEqual(score_dist({2:1.0},5),(3.0, False))
        self.assertEqual(score_dist({0:.5,2:.5},1),(0.5,True))
    def test_invalid_probability(self):
        for pmf in ({1:.7},{1:float('nan')},{1:-1,2:2}):
            with self.assertRaises(ValueError): score_dist(pmf,1)
    def test_invalid_archive_digest(self):
        with self.assertRaisesRegex(ValueError,"digest mismatch"): load_rounds(b'fake','wrong')
    def test_binary_score(self):
        s=score_binary([(.8,True),(.2,False)])
        self.assertAlmostEqual(s["brier"],.04)
        self.assertAlmostEqual(s["forecast_mean"],.5)
if __name__=='__main__':unittest.main()
