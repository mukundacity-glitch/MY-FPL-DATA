import unittest
from math import fsum
from vortex_math import metrics

class JointMinutesTests(unittest.TestCase):
    def setUp(self):
        self.history={1:[(1,{'minutes':90,'starts':1}),(2,{'minutes':0,'starts':0}),(3,{'minutes':75,'starts':1})],2:[(1,{'minutes':20,'starts':0}),(2,{'minutes':65,'starts':0}),(3,{'minutes':90,'starts':1})]}
    def test_mean_and_coherence(self):
        for desired in (0,12.5,45,89,90):
            r=metrics.candidate_joint_minutes_distributions(self.history,{1:desired,2:66},4,single_fixture_round=True)
            for pid,v in r.items():
                self.assertAlmostEqual(fsum(v['pmf'].values()),1);self.assertAlmostEqual(v['xmins'],desired if pid==1 else 66,places=8)
                self.assertLessEqual(v['starting_probability'],v['appearance_probability']+1e-8);self.assertLessEqual(v['sixty_probability'],v['appearance_probability']+1e-8)
                self.assertGreaterEqual(v['xmins']+1e-8,v['appearance_probability']+59*v['sixty_probability']);self.assertLessEqual(v['xmins'],59*v['appearance_probability']+31*v['sixty_probability']+1e-8)
    def test_substitute_60_not_forced_to_start(self):
        v=metrics.candidate_joint_minutes_distributions(self.history,{1:45,2:65},4,single_fixture_round=True)[2];self.assertGreater(v['pmf'][65,0],0)
    def test_infeasible_history_and_dgw_rejected(self):
        for target in ({1:10}, {1:100,2:45}, {1:float('nan'),2:45}):
            with self.assertRaises(ValueError):metrics.candidate_joint_minutes_distributions(self.history,target,4,single_fixture_round=True)
        with self.assertRaises(ValueError):metrics.candidate_joint_minutes_distributions(self.history,{1:45,2:45},4,single_fixture_round=False)
        for rows in ([(4,{'minutes':90,'starts':1})],[(1,{'minutes':0,'starts':1})],[(1,{'minutes':0,'starts':0})],[(1,{'minutes':91,'starts':1})]):
            with self.assertRaises(ValueError):metrics.candidate_joint_minutes_distributions({1:rows},{1:45},4,single_fixture_round=True)
    def test_support_outside_rejected_cold_start(self):
        with self.assertRaises(ValueError):metrics.candidate_joint_minutes_distributions({1:[(1,{'minutes':90,'starts':1})]},{1:0},2,single_fixture_round=True)
    def test_immutable(self):
        v=metrics.candidate_joint_minutes_distributions(self.history,{1:45,2:45},4,single_fixture_round=True)[1]
        with self.assertRaises(TypeError):v['pmf'][(90,1)]=0

if __name__=='__main__':unittest.main()
