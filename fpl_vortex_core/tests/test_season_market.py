from datetime import datetime, timezone
from unittest import TestCase
from fpl_vortex_core.market_reference.season import build

NOW=datetime(2026,12,15,tzinfo=timezone.utc)
BOOT=dict(teams=[dict(id=1,name="Alpha"),dict(id=2,name="Beta")],
 events=[dict(id=i,finished=True,data_checked=True,deadline_time=f"2026-12-{d:02}T12:00:00Z") for i,d in ((1,5),(2,12))])
GAMES=[dict(id=i,event=i,team_h=h,team_a=a,kickoff_time=f"2026-12-{d:02}T15:00:00Z",finished=True,team_h_score=1,team_a_score=0) for i,d,h,a in ((1,5,1,2),(2,12,2,1))]
RAW=("Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,AvgCH,AvgCD,AvgCA,AvgC>2.5,AvgC<2.5\n"
 "E0,05/12/2026,15:00,Alpha,Beta,1,0,2.1,3.4,3.6,1.9,2.0\n"
 "E0,12/12/2026,15:00,Beta,Alpha,1,0,2.3,3.4,3.2,1.8,2.1\n").encode()
def clubs():
 return dict(metadata=dict(season="2026-27",settled_gameweeks=[1,2],observed_xg=dict(source_tree="test",source_files_sha256={})),
  match_observations=[dict(fixture_id=g["id"],gameweek=g["event"],home_team_id=g["team_h"],away_team_id=g["team_a"],
  kickoff_utc=g["kickoff_time"],home_goals=1,away_goals=0,home_xg=2.,away_xg=.8,provider_confirmed=True,settlement="settled") for g in GAMES])

class SeasonMarketTests(TestCase):
 def test_full_season_and_reciprocal_deltas(self):
  r=build(BOOT,GAMES,clubs(),now=NOW,closing_load=lambda _:RAW)
  self.assertEqual(r["metadata"]["covered_fixture_count"],2)
  self.assertEqual(r["metadata"]["source_status"],"complete")
  self.assertEqual(len(r["teams"]),2)
  for t in r["teams"]:
   self.assertEqual(t["expected_matches"],2)
   self.assertAlmostEqual(t["attack_vs_market_total"],t["observed_xg_total"]-t["market_xg_total"])
   self.assertAlmostEqual(t["defence_vs_market_per_match"],(t["market_xgc_total"]-t["observed_xgc_total"])/2)
  self.assertAlmostEqual(sum(t["attack_vs_market_total"]+t["defence_vs_market_total"] for t in r["teams"]),0)
 def test_partial_does_not_publish_incomplete_team_totals(self):
  r=build(BOOT,GAMES,clubs(),now=NOW,closing_load=lambda _:RAW.splitlines(keepends=True)[0]+RAW.splitlines(keepends=True)[1])
  self.assertEqual(r["metadata"]["missing_fixture_ids"],[2])
  self.assertIsNone(r["teams"][0]["attack_vs_market_total"])
 def test_duplicate_or_mismatched_observation_rejected(self):
  d=clubs();d["match_observations"][0]["home_goals"]=3
  with self.assertRaises(ValueError): build(BOOT,GAMES,d,now=NOW,closing_load=lambda _:RAW)
  d=clubs();d["match_observations"].append(d["match_observations"][0])
  with self.assertRaises(ValueError): build(BOOT,GAMES,d,now=NOW,closing_load=lambda _:RAW)
 def test_unavailable_archive_does_not_fabricate_values(self):
  def fail(_): raise TimeoutError()
  r=build(BOOT,GAMES,clubs(),now=NOW,closing_load=fail)
  self.assertEqual(r["metadata"]["source_status"],"unavailable")
  self.assertIsNone(r["teams"][0]["market_xg_total"])
