from itertools import combinations
from pathlib import Path
from collections import Counter
import unittest

from fpl_vortex_core.adapters.original_wildcard_acquisition import run_wildcard

ROOT=Path(__file__).resolve().parents[2]


class WildcardAcquisition(unittest.TestCase):
    """Designed, not historical: one inferior defender competes for a squad slot."""
    def setUp(self):
        pos=[1]*2+[2]*6+[3]*5+[4]*3
        self.weeks=list(range(15,21))
        self.p=[dict(id=i, team=1+i%7, element_type=position, now_cost=50, status="a", web_name=f"p{i}")
                for i,position in enumerate(pos,1)]
        self.t=[dict(id=i,short_name=f"t{i}",name=f"Team {i}") for i in range(1,8)]
        self.m=[dict(player_id=p["id"],p_start=.95,expected_minutes=85) for p in self.p]
        self.w=[dict(player_id=p["id"],gameweek=g,fixture_count=1,
                     gameweek_expected_points=(0.001 if p["id"]==3 else 1.2+p["id"]/10+(0.41 if (p["id"]+g)%3==0 else 0)))
                for p in self.p for g in self.weeks]

    def run_model(self,weekly=None,budget=750):
        return run_wildcard(ROOT,self.p,self.t,[],self.weeks,budget_tenths=budget,models=self.m,
                            weekly_models=self.w if weekly is None else weekly,completed_gameweeks=14,solver_seconds=10)

    def test_original_acquisition_against_exhaustive_legal_lineups(self):
        r=self.run_model()
        self.assertEqual(r["version"],"wildcard-slide3-multiweek-milp-v2")
        self.assertEqual({p["id"] for p in r["squad"]},set(range(1,17))-{3})
        self.assertEqual((r["total_cost"],r["bank"]),(75.0,0.0))
        for week in r["gameweek_plans"]:
            pts={row["player_id"]:row["gameweek_expected_points"] for row in self.w if row["gameweek"]==week["gameweek"]}
            best=-1
            for xi in combinations(r["squad"],11):
                roles=Counter(p["position"] for p in xi)
                if roles["GK"]==1 and roles["DEF"]>=3 and roles["MID"]>=2 and roles["FWD"]>=1:
                    values=[pts[p["id"]] for p in xi]; best=max(best,sum(values)+max(values))
            self.assertAlmostEqual(week["captain_adjusted_xpts"],best)
        self.assertFalse(r["data_health"]["candidate_filter_applied"])

    def test_missing_week_duplicate_and_unaffordable_fail_without_fallback(self):
        for batch in (self.w[:-1]+self.w[:1], [row for row in self.w if row["gameweek"]!=20]):
            with self.assertRaises(ValueError):
                self.run_model(batch)
        with self.assertRaises(ValueError):
            self.run_model(budget=749)
