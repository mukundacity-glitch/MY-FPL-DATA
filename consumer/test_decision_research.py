import unittest
from copy import deepcopy
from decision_research import differential, rank, score, summary, matched_random

class DecisionResearchTests(unittest.TestCase):
    def setUp(self):
        self.players=[dict(player_id=i,position="MID" if i<=6 else "DEF",status="a",
            coverage="complete",fixture_count=1,team_id=1,xpts=20-i,xmins=90,
            ownership=5,official_ep_next=i,form=i,ppg=i) for i in range(1,13)]
        self.p=dict(season="2026-27",gameweek=16,deadline="2026-12-19T12:00:00Z",
            forecast_at="2026-12-18T12:00:00Z",captured_at="2026-12-18T13:00:00Z",
            forecast_sha256="a"*64,selected_math={"version":"test"},players=self.players,
            fixtures=[dict(fixture_id=1,home_team_id=1,away_team_id=2)])
        self.o=dict(sha256="b"*64,payload=dict(season="2026-27",gameweek=16,
            deadline=self.p["deadline"],settled_at="2026-12-21T12:00:00Z",
            players=[dict(player_id=i,fixture_ids=[1],total_points=20-i) for i in range(1,13)],
            fixtures=[dict(id=1,team_h=1,team_a=2)]))
    def test_same_pool_and_determinism(self):
        r=score(self.p,self.o)
        self.assertEqual([x["player_id"] for x in r["picks"]],[1,2,3,4,5])
        self.assertEqual(r["differential"]["actual_points"],85)
        self.assertAlmostEqual(r["differential"]["random_expected_points"],82.5)
        self.assertEqual(r,score(self.p,self.o))
        self.assertFalse(r["promotion_allowed"])
    def test_never_select_post_outcome(self):
        self.o["payload"]["players"].pop(0)
        self.assertEqual(score(self.p,self.o)["status"],"unscorable")
    def test_changed_fixture(self):
        self.o["payload"]["fixtures"][0]["id"]=2
        self.assertEqual(score(self.p,self.o)["status"],"unscorable")
    def test_eligibility(self):
        self.players[0]["ownership"]=10
        self.players[1]["xmins"]=59
        self.players[2]["status"]="i"
        self.assertEqual(rank(differential(self.players),"xpts")[0]["player_id"],4)
    def test_no_post_deadline_capture(self):
        self.p["captured_at"]="2026-12-20T12:00:00Z"
        with self.assertRaisesRegex(ValueError,"chronology"):
            score(self.p,self.o)
    def test_missing_baseline_not_zero(self):
        self.players[0]["official_ep_next"]=None
        self.assertIsNone(score(self.p,self.o)["baselines"]["official_ep_next"])
    def test_summary_keeps_versions_separate(self):
        a=score(self.p,self.o); b=deepcopy(a); b["selected_math"]={"version":"other"}
        r=summary([a,b])
        self.assertEqual(len(r["versions"]),2)
        self.assertFalse(r["promotion_allowed"])
        self.assertEqual(summary([])["settled_gameweeks"],0)
    def test_random_without_replacement(self):
        rows=self.players[:5]
        m=matched_random(rows,rows,{r["player_id"]:1 for r in rows},1)
        self.assertEqual(m["random_draw_tie_fraction"],1)
        self.assertFalse(m["beat_random_mean"])
