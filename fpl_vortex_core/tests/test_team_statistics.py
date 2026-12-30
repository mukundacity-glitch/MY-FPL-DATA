from datetime import datetime, timezone
import json
import unittest
from unittest.mock import patch

from fpl_vortex_core.publishing.team_statistics import build, cell, points_by_side


def sample():
    f=dict(id=100,event=14,finished=True,kickoff_time="2026-12-05T14:00:00Z",team_h=1,team_a=2,
           team_h_score=2,team_a_score=0, stats=[dict(identifier="bps",h=[dict(element=11,value=1)],a=[])])
    event={"elements":[dict(id=11,explain=[dict(fixture=100,stats=[
        dict(identifier="minutes",value=90,points=2),
        dict(identifier="defensive_contribution",value=11,points=2)])]),
        dict(id=12,explain=[dict(fixture=100,stats=[dict(identifier="minutes",value=90,points=2)])])]}
    return f,{14:event}


class TeamStatisticsTest(unittest.TestCase):
    def test_points_need_actual_fixture_attribution(self):
        f,e=sample()
        found,proof=points_by_side(e,{100:f})
        self.assertEqual(found[100]["h"],4)
        self.assertEqual(found[100]["h_dc"],1)
        self.assertFalse(found[100]["complete"])
        self.assertEqual(proof["fixtures_with_unresolved_player_side"],[100])
        def load(route):
            self.assertEqual(route,"element-summary/12/")
            now=datetime.now(timezone.utc)
            return json.dumps({"history":[dict(element=12,fixture=100,was_home=False,round=14,
                    kickoff_time=f["kickoff_time"],opponent_team=1,minutes=90,total_points=2)]}).encode(),now,now
        found,proof=points_by_side(e,{100:f},history_load=load)
        self.assertEqual(found[100]["a"],2)
        self.assertTrue(found[100]["complete"])
        self.assertFalse(proof["fixtures_with_unresolved_player_side"])

    def test_coverage_labels_do_not_coerce_unknown_to_zero(self):
        self.assertEqual(cell(0,2,2)["display"],"0")
        self.assertEqual(cell(0,0,0)["display"],"No matches")
        self.assertEqual(cell(2.75,2,3)["display"],"Partial (2/3)")
        self.assertIsNone(cell(2.75,2,3)["value"])
        self.assertEqual(cell(0,0,3)["display"],"Not available")

    def test_all_home_away_and_future_fixture_content(self):
        f,e=sample()
        boot={"teams":[dict(id=i,code=i+20,name=str(i),short_name=str(i)) for i in (1,2)]}
        stats={"metadata":dict(season="2026-27",settled_gameweeks=[14])}
        future={"metadata":{"start_gameweek":15},"schedule":{"pending":[dict(event=15,team_h=1,team_a=2)]},
                "team_fixture_forecasts":[dict(gameweek=15,team_id=1,opponent_id=2,venue="A",
                     kickoff_utc="2026-12-13T18:00:00Z")]}
        with patch("fpl_vortex_core.publishing.team_statistics.xg_rows",return_value=({100:(1.9,.4)},{"fixture_count":1})):
            doc=build(".",boot,[f],e,stats,future)
        home,away=doc["teams"]
        self.assertEqual(home["views"]["all"]["totals"]["clean_sheets"]["value"],1)
        self.assertEqual(home["views"]["all"]["totals"]["observed_xgd"]["value"],1.5)
        self.assertEqual(away["views"]["away"]["totals"]["observed_xgc"]["value"],1.9)
        self.assertEqual(home["views"]["home"]["last_five"],"W")
        self.assertEqual(home["views"]["away"]["last_five"],"No matches")
        self.assertEqual(home["views"]["all"]["per_match"]["clean_sheets"]["display"],"100.0%")
        self.assertEqual(home["views"]["all"]["totals"]["fpl_points"]["display"],"Not available")
        self.assertEqual(home["next_five_gameweeks"][0]["display"],"2 (A) / Pending fixture")
        self.assertEqual(away["next_five_gameweeks"][1]["display"],"Blank GW")
