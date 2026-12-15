"""Regression checks for descriptive adjustment and leakage-safe reconstruction."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from unittest import TestCase
from fpl_vortex_core.publishing.fixture_adjusted import build, fit, backtest, _adjust


def sample():
    teams=[dict(team_id=i,name=str(i)) for i in range(1,5)]
    rows=[]; events=[]
    fixtures=[[(1,2),(3,4)],[(2,3),(4,1)],[(1,3),(2,4)],
              [(2,1),(4,3)],[(3,2),(1,4)],[(3,1),(4,2)]]
    for gw,pairs in enumerate(fixtures,1):
        dt=datetime(2026,8,20,tzinfo=timezone.utc)+timedelta(days=7*gw)
        events.append(dict(id=gw,deadline_time=(dt-timedelta(hours=2)).isoformat()))
        for h,a in pairs:
            hn,an=1.5+h*.1,.8+a*.1
            rows.append(dict(fixture_id=len(rows)+1,gameweek=gw,kickoff_utc=dt.isoformat(),
                home_team_id=h,away_team_id=a,home_goals=2,away_goals=1,
                home_xg=hn+.2,away_xg=an,home_npxg=hn,away_npxg=an,
                home_penalty_xg=.2,away_penalty_xg=0.,
                settlement="settled",provider_confirmed=True))
    doc=dict(teams=teams,match_observations=rows,metadata=dict(season="2026-27",
        settled_gameweeks=list(range(1,7)),observed_xg=dict(source_tree="test",source_files_sha256={})))
    return doc,events


class FixtureAdjustedTests(TestCase):
    def test_penalty_and_reciprocal_raw_and_adjusted_components(self):
        doc,events=sample()
        result=build(doc,events)
        self.assertEqual(result["metadata"]["source_status"],"complete")
        self.assertEqual(len(result["team_matches"]),24)
        self.assertEqual(len(result["teams"]),4)
        for r in result["team_matches"]:
            self.assertAlmostEqual(r["raw_xg"],r["npxg"]+r["penalty_xg"])
            self.assertAlmostEqual(r["adjusted_xg"],r["adjusted_npxg"]+r["penalty_xg"])
            self.assertAlmostEqual(r["adjusted_xgc"],r["adjusted_npxgc"]+r["penalty_xgc"])
        for t in result["teams"]:
            self.assertEqual(t["covered"],6)
            self.assertGreater(t["adjusted_xg"],0)
            self.assertGreater(t["adjusted_xgc"],0)
        self.assertEqual(sorted(t["adjusted_xg_rank"] for t in result["teams"]),[1,2,3,4])

    def test_neutral_venue_normalizes_identical_relative_strength(self):
        doc,_=sample()
        row=doc["match_observations"][0]
        row.update(home_npxg=2.,away_npxg=1.,home_penalty_xg=0.,away_penalty_xg=0.)
        strengths={(i,s,k):1. for i in (1,2,3,4) for s in ("home","away") for k in ("attack","defence")}
        state=(strengths,{"home":2.,"away":1.},{"home":0.,"away":0.})
        self.assertEqual(_adjust(row,"home",state),(1.5,1.5,1.5,1.5))
        self.assertEqual(_adjust(row,"away",state),(1.5,1.5,1.5,1.5))
        strengths[2,"away","defence"]=2.
        self.assertEqual(_adjust(row,"home",state)[0],.75)

    def test_missing_split_blocks_adjusted_rankings_not_raw_source(self):
        doc,events=sample()
        doc["match_observations"][0]["home_npxg"]=None
        result=build(doc,events)
        self.assertEqual(result["metadata"]["covered_fixture_count"],11)
        self.assertEqual(result["metadata"]["missing_fixture_ids"],[1])
        self.assertTrue(all(t["adjusted_xg"] is None for t in result["teams"]))
        self.assertIsNone(result["backtest"])

    def test_invalid_penalty_split_rejected(self):
        doc,events=sample()
        doc["match_observations"][0]["home_penalty_xg"]=.7
        with self.assertRaisesRegex(ValueError,"do not reconcile"):
            build(doc,events)

    def test_duplicate_fixture_rejected(self):
        doc,events=sample()
        doc["match_observations"].append(doc["match_observations"][0])
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            build(doc,events)

    def test_backtest_predictions_do_not_use_target_outcomes(self):
        doc,events=sample()
        result=build(doc,events)["backtest"]
        self.assertEqual(result["gameweeks"],[5,6])
        self.assertEqual(result["fixture_count"],4)
        changed=deepcopy(doc)
        for r in changed["match_observations"]:
            if r["gameweek"]==6:
                r["home_xg"]+=5
                r["home_npxg"]+=5
                r["home_goals"]=9
        other=build(changed,events)["backtest"]
        self.assertEqual([r["adjusted"] for r in result["matches"]],
                         [r["adjusted"] for r in other["matches"]])
        self.assertNotEqual(result["metrics"]["adjusted"]["xg"]["mae"],
                            other["metrics"]["adjusted"]["xg"]["mae"])

    def test_blank_or_postponed_round_never_leaks(self):
        doc,events=sample()
        postponed=doc["match_observations"][0]
        postponed["kickoff_utc"]=events[-1]["deadline_time"]
        result=build(doc,events)["backtest"]
        self.assertEqual(result["gameweeks"],[6])
        self.assertEqual(result["matches"][0]["training_fixtures"],9)
