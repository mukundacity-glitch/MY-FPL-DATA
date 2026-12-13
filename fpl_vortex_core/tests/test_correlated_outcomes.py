import unittest
import numpy as np
from fpl_vortex_core.decision_engine.correlated_outcomes import fit_marginal, generate

class OutcomeTests(unittest.TestCase):
    def test_exact_marginal_and_support(self):
        rows=[(20,1),(30,3),(90,2),(90,8)]*30
        masses,laws=fit_marginal(rows,.8,.6,3.7)
        mean=0
        for mass,law in zip(masses,laws):
            if law is not None:
                v,cdf=law
                mean+=mass*float(np.diff(np.r_[0.,cdf])@v[:,1])
        self.assertAlmostEqual(mean,3.7,places=6)
        with self.assertRaises(ValueError):
            fit_marginal(rows,.8,.6,99)
    def test_shared_seed_and_same_team_correlation(self):
        meta=dict(season="2026-27",calculated_at="2026-12-01T00:00:00Z",selected_math={"scoring":"test"})
        doc=dict(metadata=meta,roster=[dict(player_id=i,team_id=1,position="MID") for i in [1,2]],
                 tables={"team_fixture":[dict(fixture_id=1,gameweek=15,home_team_id=1,away_team_id=2)],
                 "player_fixture":[dict(player_id=i,fixture_id=1,gameweek=15,appearance_probability=1.,
                       sixty_minute_probability=1.,analytical_xpts=5.) for i in [1,2]],
                 "player_gameweek":[dict(player_id=i,gameweek=15,fixture_count=1,coverage="complete") for i in [1,2]]})
        evidence=dict(season="2026-27",rules_version="test",observed_at="2026-11-30T00:00:00Z",
                      rows=[dict(player_id=i,fixture_id=i,position="MID",minutes=90,
                                 points=2 if i%2 else 8,settled_at="2026-11-29T00:00:00Z") for i in range(1,81)])
        kwargs=dict(weeks=[15],players=[1,2],draws=2000,seed=42)
        a=generate(doc,evidence,**kwargs); b=generate(doc,evidence,**kwargs)
        self.assertEqual(a,b)
        vals=np.array([[r[15][i]["points"] for i in [1,2]] for r in a["draws"]])
        self.assertGreater(np.corrcoef(vals.T)[0,1],.1)
        self.assertLess(abs(vals.mean()-5),.25)
