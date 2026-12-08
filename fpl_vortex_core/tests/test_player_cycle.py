import unittest
from fpl_vortex_core.benchmark.player_cycle import score_player_estimates


class PlayerCycleTests(unittest.TestCase):
    def test_pairs_use_identical_players_and_preserve_missing_outcomes(self):
        t = "2026-12-05T11:00:00Z"
        m=dict(gameweek=14,model="test",observed_at="2026-12-05T07:00:00Z",
               generated_at="2026-12-05T07:30:00Z",target_deadline=t,
               availability="means_only_no_distributions",production_release_enabled=False)
        p=dict(gameweek=14, xpts=4.5, official_ep_next=3.0, expected_minutes=76.,position="DEF")
        f=dict(metadata=m,players=[dict(p,player_id=1),dict(p,player_id=2),dict(p,player_id=3,official_ep_next=None)])
        event=dict(id=14,finished=True,data_checked=True,deadline_time=t)
        actual=dict(elements=[dict(id=i,stats=dict(total_points=6,minutes=90)) for i in (1,3,4)])
        result=score_player_estimates(f,event=event,outcomes=actual,settled_at="2026-12-07T08:00:00Z")
        self.assertEqual(result["paired"]["matched"],1)
        self.assertEqual(result["paired"]["model_mae"],1.5)
        self.assertEqual(result["paired"]["official_mae"],3)
        self.assertEqual(result["minutes_matched"],2)
        self.assertEqual(result["coverage"],{"no_official_outcome":1,"no_pre_deadline_comparator":1})
        self.assertEqual(result["unforecast_official_players"],1)
        self.assertFalse(result["promotion_allowed"])
        self.assertIsNone(score_player_estimates(f,event={**event,"data_checked":False},
                      outcomes=actual,settled_at="2026-12-07T08:00:00Z"))
