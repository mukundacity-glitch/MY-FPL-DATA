from datetime import datetime, timezone
import json
import csv
import io
from urllib.error import HTTPError
import unittest
from unittest.mock import patch

from fpl_vortex_core.publishing.team_statistics import build, cell, points_by_side, xg_rows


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


class LiveObservedXGTest(unittest.TestCase):
    def setUp(self):
        self.f, _ = sample()
        self.teams = [{"id":1,"code":101},{"id":2,"code":102}]
        self.commit = "a"*40
        self.row = dict(gameweek="14",kickoff_time="2026-12-05T14:00:00",
                        home_team="101.0",away_team="102.0",home_score="2",away_score="0",
                        finished="True",stats_processed="True",home_expected_goals_xg="1.80",
                        away_expected_goals_xg="0.0",tournament="prem")

    def loader(self, rows, *, missing=False):
        calls = []
        def load(url):
            calls.append(url)
            if url.endswith("/commits/main"):
                return json.dumps({"sha":self.commit}).encode()
            self.assertIn("/"+self.commit+"/data/2026-2027/By%20Gameweek/GW14/fixtures.csv",url)
            if missing:
                raise HTTPError(url,404,"missing",None,None)
            out = io.StringIO()
            writer = csv.DictWriter(out,fieldnames=list(self.row))
            writer.writeheader()
            writer.writerows(rows)
            return out.getvalue().encode()
        return load,calls

    def test_live_xg_preserves_zero_and_provider_provenance(self):
        load,calls = self.loader([self.row])
        result,receipt = xg_rows(".", "2026-27",{100:self.f},self.teams,load=load)
        self.assertEqual(result,{100:(1.8,0.0)})
        self.assertEqual(receipt["source_tree"],self.commit)
        self.assertEqual(receipt["fixture_count"],1)
        self.assertEqual(receipt["missing_fixture_ids"],[])
        self.assertEqual(len(receipt["source_files_sha256"]["GW14"]),64)
        self.assertEqual(len(calls),2)

    def test_missing_or_corrected_match_is_not_zero_or_forecast(self):
        for rows,missing in [([],True),([dict(self.row,home_score="3")],False),
                             ([dict(self.row,home_expected_goals_xg="")],False),
                             ([dict(self.row,stats_processed="False",home_expected_goals_xg="0")],False),
                             ([dict(self.row,kickoff_time="2026-12-05T15:00:00")],False)]:
            with self.subTest(rows=rows,missing=missing):
                load,_ = self.loader(rows,missing=missing)
                result,receipt = xg_rows(".", "2026-27",{100:self.f},self.teams,load=load)
                self.assertEqual(result,{})
                self.assertEqual(receipt["missing_fixture_ids"],[100])

    def test_duplicate_and_invalid_xg_are_rejected(self):
        for rows in [[self.row,self.row],[dict(self.row,home_expected_goals_xg="nan")]]:
            load,_ = self.loader(rows)
            with self.assertRaises(ValueError):
                xg_rows(".", "2026-27",{100:self.f},self.teams,load=load)

    def test_penalty_split_is_verified_not_assumed(self):
        self.row.update(home_non_penalty_xg="1.01",away_non_penalty_xg="0.0")
        load,_ = self.loader([self.row])
        result,receipt=xg_rows(".", "2026-27",{100:self.f},self.teams,load=load)
        self.assertEqual(result,{100:(1.8,0.)})
        self.assertEqual(receipt["non_penalty_pairs"],{100:(1.01,0.)})
        load,_ = self.loader([dict(self.row,home_non_penalty_xg="1.9")])
        result,receipt=xg_rows(".", "2026-27",{100:self.f},self.teams,load=load)
        self.assertEqual(result,{100:(1.8,0.)})
        self.assertEqual(receipt["non_penalty_pairs"],{})

    def test_empty_season_does_not_contact_provider(self):
        result,receipt = xg_rows(".", "2027-28",{},self.teams,
                                  load=lambda url:self.fail("unexpected request"))
        self.assertEqual(result,{})
        self.assertEqual(receipt["expected_fixture_count"],0)

    def test_future_season_path_is_dynamic(self):
        calls=[]
        def load(url):
            calls.append(url)
            if url.endswith("/commits/main"):
                return json.dumps({"sha":self.commit}).encode()
            raise HTTPError(url,404,"missing",None,None)
        f=dict(self.f,kickoff_time="2027-12-05T14:00:00Z")
        xg_rows(".", "2027-28",{100:f},self.teams,load=load)
        self.assertIn("/data/2027-2028/",calls[1])


    def test_broader_stats_flag_does_not_discard_present_xg(self):
        load,_ = self.loader([dict(self.row,stats_processed="False")])
        result,receipt = xg_rows(".", "2026-27",{100:self.f},self.teams,load=load)
        self.assertEqual(result,{100:(1.8,0.0)})
        self.assertEqual(receipt["provider_stats_incomplete_fixture_ids"],[100])

    def test_provider_outage_does_not_block_official_tables(self):
        def load(url):
            raise TimeoutError("provider unavailable")
        result,receipt = xg_rows(".", "2026-27",{100:self.f},self.teams,load=load)
        self.assertEqual(result,{})
        self.assertEqual(receipt["source_status"],"provider_unavailable")
        self.assertEqual(receipt["missing_fixture_ids"],[100])
        self.assertEqual(receipt["unavailable_gameweeks"],[14])


    def test_provisional_match_can_be_verified_without_reclassifying_fpl(self):
        load,_ = self.loader([self.row])
        f=dict(self.f,finished=False,finished_provisional=True)
        result,_ = xg_rows(".", "2026-27",{100:f},self.teams,load=load)
        self.assertEqual(result,{100:(1.8,0.0)})
        with self.assertRaises(ValueError):
            xg_rows(".", "2026-27",{100:dict(f,finished_provisional=False)},self.teams,load=load)

    def test_completed_match_evidence_stays_separate_from_settled_totals(self):
        f,e=sample()
        provisional=dict(f,id=101,event=15,finished=False,finished_provisional=True,
                         kickoff_time="2026-12-12T14:00:00Z",team_h_score=1,team_a_score=1)
        future_fixture=dict(f,id=102,event=16,finished=False,finished_provisional=False,
                            kickoff_time="2026-12-19T14:00:00Z",team_h_score=None,team_a_score=None)
        boot={"teams":[dict(id=i,code=i+20,name=str(i),short_name=str(i)) for i in (1,2)]}
        stats={"metadata":dict(season="2026-27",settled_gameweeks=[14])}
        future={"metadata":{"start_gameweek":16},"schedule":{"pending":[]},"team_fixture_forecasts":[]}
        with patch("fpl_vortex_core.publishing.team_statistics.xg_rows",
                   return_value=({100:(1.9,.4),101:(2.1,1.1)},{"fixture_count":2})) as reader:
            doc=build(".",boot,[f,provisional,future_fixture],e,stats,future)
        self.assertEqual(set(reader.call_args.args[2]),{100,101})
        self.assertEqual(doc["metadata"]["settled_fixture_count"],1)
        self.assertEqual(doc["metadata"]["observed_xg"]["fixture_count"],1)
        self.assertEqual(doc["metadata"]["match_observations"]["awaiting_settlement_observed_count"],1)
        self.assertEqual(doc["match_observations"][1]["settlement"],"awaiting_official_settlement")
        self.assertEqual(doc["match_observations"][1]["home_xg"],2.1)
        self.assertEqual(doc["teams"][0]["views"]["all"]["totals"]["observed_xg"]["value"],1.9)


class PublicProviderRecoveryTest(unittest.TestCase):
    def test_rest_outage_resolves_same_live_git_ref(self):
        from fpl_vortex_core.publishing.team_statistics import _xg_fetch, XG_REPOSITORY
        url = f"https://api.github.com/repos/{XG_REPOSITORY}/commits/main"
        with patch("fpl_vortex_core.publishing.team_statistics.urlopen", side_effect=HTTPError(url,403,"rate limited",None,None)), patch("fpl_vortex_core.publishing.team_statistics._public_xg_head", return_value="b"*40) as resolve:
            self.assertEqual(json.loads(_xg_fetch(url)), {"sha":"b"*40})
            resolve.assert_called_once_with()

    def test_public_git_ref_requires_exact_identity(self):
        from fpl_vortex_core.publishing.team_statistics import _public_xg_head
        with patch("fpl_vortex_core.publishing.team_statistics.subprocess.check_output", return_value="a"*40+"\trefs/heads/main\n"):
            self.assertEqual(_public_xg_head(),"a"*40)
        with patch("fpl_vortex_core.publishing.team_statistics.subprocess.check_output", return_value="a"*40+"\trefs/heads/other\n"):
            with self.assertRaises(ValueError):
                _public_xg_head()
