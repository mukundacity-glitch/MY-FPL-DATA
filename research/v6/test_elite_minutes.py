import importlib.util
import itertools
import unittest
AVAILABLE=all(importlib.util.find_spec(k) for k in ('numpy','sklearn'))
if AVAILABLE:
    import numpy as np
    from elite_minutes import *
    from elite_lineup import marginals,sample,condition_team,sample_team

@unittest.skipUnless(AVAILABLE,'optional isolated research dependencies not installed')
class EliteResearchTests(unittest.TestCase):
    def test_features_reject_future(self):
        with self.assertRaises(ValueError):features([(5,{'minutes':90,'starts':1})],5)
    def test_reject_start_zero(self):
        with self.assertRaises(ValueError):features([(1,{'minutes':0,'starts':1})],2)
    def test_probability_mass(self):
        p=np.ones(len(STATES))/len(STATES)
        summary=summarize(p)
        self.assertLessEqual(summary[1],summary[2])
        self.assertLessEqual(summary[3],summary[2])
        self.assertAlmostEqual(complete(class_probs(p),p).sum(),1)
        self.assertTrue(np.allclose(complete(class_probs(p),p),p))
    def test_reject_invalid_mass(self):
        with self.assertRaises(ValueError):summarize(np.ones(len(STATES)))
    def test_exact_lineup_oracle(self):
        p=np.array([.15,.4,.8,.9]); combinations=list(itertools.combinations(range(4),2)); weights=np.array([np.prod([q if i in c else 1-q for i,q in enumerate(p)]) for c in combinations])
        exact=np.array([sum(w for c,w in zip(combinations,weights) if i in c)/weights.sum() for i in range(4)])
        self.assertTrue(np.allclose(marginals(p,2),exact))
        sims=sample(p,2,np.random.default_rng(9),20000)
        self.assertTrue(np.all(sims.sum(axis=1)==2))
        self.assertTrue(np.max(abs(sims.mean(axis=0)-exact))<.015)
    def test_impossible(self):
        with self.assertRaises(ValueError):marginals([0,0],1)
    def test_team_coherence(self):
        p=np.ones(len(STATES))/len(STATES);pmf=np.tile(p,(18,1));pos=[1,1]+[2]*5+[3]*7+[4]*4
        q=condition_team(pmf,pos);starts=np.array([summarize(v)[1] for v in q])
        self.assertAlmostEqual(sum(starts),11);self.assertAlmostEqual(sum(starts[:2]),1)
        sims=sample_team(pmf,pos,np.random.default_rng(2),100)
        self.assertTrue(np.all(sims.sum(axis=1)==11));self.assertTrue(np.all(sims[:,:2].sum(axis=1)==1))
    def test_point_distribution(self):
        hist=[(1,{'minutes':0,'starts':0,'total_points':-1}),(2,{'minutes':90,'starts':1,'total_points':6})]
        p=np.zeros(len(STATES));p[0]=.3;p[STATE_INDEX[90,1]]=.7
        groups=point_groups([h for _,h in hist])
        q=points_pmf(p,hist,groups)
        self.assertAlmostEqual(q[-1],.3);self.assertAlmostEqual(q[6],.7)
