import importlib.util
import unittest
AVAILABLE=all(importlib.util.find_spec(k) for k in ('numpy','scipy','sklearn'))
if AVAILABLE:
    import numpy as np
    from elite_fixture_sim import vector_score,sample_team_intervals,fixture_simulate,FEATURES,POSITIONS
    from elite_minutes import STATES,STATE_INDEX
    from vortex_math._core.fpl_scoring import FixtureEvents,score_fixture
    from elite_policy import *
    from elite_team_challenger import joint_pmf,matrix,fit_predict

@unittest.skipUnless(AVAILABLE,'optional isolated research dependencies not installed')
class FixturePolicyTests(unittest.TestCase):
    def test_exact_vector_scoring(self):
        rng=np.random.default_rng(8);n=100;pos=rng.integers(1,5,n);e={k:rng.integers(0,3,n) for k in FEATURES}
        e['minutes']=rng.integers(0,91,n);e['red_cards']=rng.integers(0,2,n);e['yellow_cards']=np.where(e['red_cards']>0,e['yellow_cards'],np.minimum(1,e['yellow_cards']))
        e['clean_sheets']=((e['minutes']>=60)&(e['goals_conceded']==0)).astype(int);e['bonus']=rng.integers(0,4,n);e['defensive_contribution']=rng.integers(0,20,n)
        expected=[sum(score_fixture('2026-27',POSITIONS[int(pos[i])],FixtureEvents(**{k:int(v[i]) for k,v in e.items()})).values()) for i in range(n)]
        self.assertTrue(np.array_equal(vector_score(pos,e),expected))
    def test_substitution_constraints(self):
        pos=[1]*2+[2]*5+[3]*5+[4]*3;p=np.zeros(len(STATES))
        for k,v in [((0,0),.2),((45,0),.3),((45,1),.3),((90,1),.2)]:p[STATE_INDEX[k]]=v
        pmf=np.tile(p,(len(pos),1));a,b,red,start,sub=sample_team_intervals(pmf,pos,200,np.random.default_rng(4),.05)
        self.assertTrue(np.all(start.sum(axis=1)==11));self.assertTrue(np.all(start[:,:2].sum(axis=1)==1))
        self.assertTrue(np.all(sub<=5));self.assertTrue(np.all((b-a).sum(axis=1)<=990))
        # Maximum 11 active, at all integer minutes.
        for t in range(90):self.assertTrue(np.all(((a<=t)&(b>t)).sum(axis=1)<=11))
    def test_bivariate_mass(self):
        p=joint_pmf([1.8,1.2],.2)
        self.assertAlmostEqual(p.sum(),1)
        self.assertAlmostEqual(np.sum(p.sum(axis=1)*np.arange(len(p))),1.8,places=8)
        self.assertAlmostEqual(np.sum(p.sum(axis=0)*np.arange(len(p))),1.2,places=8)
    def test_future_features_do_not_read_scores(self):
        x,y=matrix([{'team_h':1,'team_a':2}],[1,2],include_outcomes=False)
        self.assertEqual(len(y),0);self.assertEqual(x.shape,(2,6))
    def make_market(self):
        pos=[1]*2+[2]*5+[3]*5+[4]*3+[3,3]
        m={i+1:{'element_type':p,'team':(i%8)+1,'now_cost':50} for i,p in enumerate(pos)}
        return m,State(tuple((p,50) for p in range(1,16)),250,1,CHIPS)
    def test_ft_hits_sale_price_and_free_hit(self):
        m,s=self.make_market();m[8]['now_cost']=55
        self.assertEqual(sell_price(50,55),52)
        q,ids,hits=transition(s,Action((8,9),(16,17)),m)
        self.assertEqual(hits,4);self.assertEqual(q.ft,1);self.assertEqual(q.cash,252)
        q,ids,hits=transition(s,Action((8,),(16,),'free_hit'),m)
        self.assertEqual(q.holdings,s.holdings);self.assertEqual(q.cash,s.cash);self.assertEqual(q.ft,s.ft);self.assertNotIn('free_hit',q.chips)
        q,ids,hits=transition(s,Action((8,),(16,),'wildcard'),m)
        self.assertEqual(hits,0);self.assertEqual(q.ft,s.ft);self.assertIn(16,dict(q.holdings))
    def test_illegal_and_cap(self):
        m,s=self.make_market()
        with self.assertRaises(ValueError):transition(s,Action((1,),(16,)),m)
        s=State(s.holdings,s.cash,5,s.chips);q,_,_=transition(s,Action(),m);self.assertEqual(q.ft,5)
    def test_exact_restricted_oracle(self):
        m,s=self.make_market();s=State(s.holdings,s.cash,1,())
        weeks=[15,16];f={g:{p:2. for p in m} for g in weeks};f[15][16]=6.;f[16][17]=10.
        actions={15:[Action(),Action((8,),(16,))],16:[Action(),Action((9,),(17,))]}
        result=optimize(s,m,weeks,f,beam_width=None,restricted_actions=actions)
        outcomes=[]
        for a in actions[15]:
            x,ids,hit=transition(s,a,m);val=choose_lineup(ids,f[15],m)[0]-hit
            for b in actions[16]:
                y,ids,hit=transition(x,b,m);outcomes.append(val+.9*(choose_lineup(ids,f[16],m)[0]-hit))
        self.assertAlmostEqual(result['ev'],max(outcomes));self.assertEqual(result['search']['pruned'],0)
    def test_milp_legal(self):
        m,s=self.make_market();v={p:float(p) for p in m};squad,status=draft_milp(sorted(m),m,v,1000,time_limit=3)
        self.assertTrue(legal(squad,m));self.assertLessEqual(sum(m[p]['now_cost'] for p in squad),1000)
