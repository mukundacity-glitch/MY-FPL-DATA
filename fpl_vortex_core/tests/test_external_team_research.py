import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fpl_vortex_core.ingestion import external_team_research as e


def results():
    data = ["Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,FTR,B365H"]
    data.extend(f"E0,01/11/2025,Club{i},Club{j},2,1,H,1.55"
                for i in range(20) for j in range(20) if i != j)
    return "\n".join(data).encode()


def table():
    return [dict(league="Premier League (England)", season="2026/27", team=f"Club {i}",
                 played=6, points=12, xG=8.5, xGA=4.6, xPts=11.4) for i in range(20)]


class ExternalTeamResearch(unittest.TestCase):
    def test_full_historical_results_exclude_odds_and_do_not_claim_freshness(self):
        with TemporaryDirectory() as d, patch.object(e, "_read", return_value=(results(), None)):
            r = e.collect_outcomes(d)
            self.assertEqual(r["rows"], 380)
            self.assertFalse(r["feature_pre_deadline_verified"])
            self.assertFalse(r["production_release_enabled"])
            x = json.loads((Path(d) / r["research_sha256"] / "research.json").read_bytes())
            self.assertNotIn("B365H", x["rows"][0])

    def test_historical_mixed_league_incomplete_and_invalid_result_fail(self):
        for invalid in (results().replace(b"E0,", b"E1,", 1),
                        results().replace(b",2,1,H", b",2,1,D", 1),
                        b"\n".join(results().splitlines()[:-1])):
            with self.subTest(invalid=invalid[:80]), self.assertRaises(ValueError):
                e.normalize_outcomes_2526(invalid)

    def test_table_rejects_wrong_edition_duplicate_and_fake_data(self):
        r = table()
        self.assertEqual(len(e.normalize_apify_table(json.dumps(r).encode(), expected_season="2026-27")), 20)
        for bad in (r[:-1], [r[0],*r[:-1]], [{**r[0],"xPts":float("nan")},*r[1:]],
                    [{**r[0],"season":"2025/26"},*r[1:]]):
            with self.subTest(bad=bad[0]), self.assertRaises(ValueError):
                e.normalize_apify_table(json.dumps(bad).encode(), expected_season="2026-27")

    def test_manual_run_is_bounded_and_does_not_persist_the_key(self):
        with TemporaryDirectory() as d, patch.dict(e.os.environ, {"APIFY_TOKEN": "test_secret"}), \
             patch.object(e, "_read", return_value=(json.dumps(table()).encode(), "20")) as mock:
            receipt = e.run_apify(d, expected_season="2026-27", max_charge_usd=".10")
            mock.assert_called_once()
            req = mock.call_args.args[0]
            self.assertEqual(req.get_method(), "POST")
            self.assertEqual(req.get_header("Authorization"), "Bearer test_secret")
            self.assertNotIn("test_secret", req.full_url)
            self.assertNotIn("test_secret", json.dumps(receipt))
            self.assertEqual(json.loads(req.data), e.APIFY_INPUT)
            query = parse_qs(urlsplit(req.full_url).query)
            self.assertEqual(query["maxTotalChargeUsd"], ["0.10"])
            self.assertEqual(query["restartOnError"], ["false"])
            self.assertEqual(query["forcePermissionLevel"], ["LIMITED_PERMISSIONS"])

    def test_no_approval_or_key_never_starts_actor_offline_import_never_calls_network(self):
        with TemporaryDirectory() as tmp, patch.dict(e.os.environ, {}, clear=True), \
             patch.object(e, "_read") as mock:
            for budget in (None, "0", "NaN", "1.01", ".001", ".10"):
                with self.subTest(budget=budget), self.assertRaises(ValueError):
                    e.run_apify(tmp, expected_season="2026-27", max_charge_usd=budget)
            payload = Path(tmp) / "table.json"
            payload.write_text(json.dumps(table()))
            result = e.import_apify(tmp, payload, expected_season="2026-27",
                                    observed_at="2026-12-08T08:00:00Z")
            self.assertFalse(result["model_promotion_allowed"])
            mock.assert_not_called()

    def test_public_understat_fact_is_separate_and_unplayed_has_no_xg(self):
        row = dict(id="123", isResult=True, datetime="2026-08-15 15:00:00",
                   h={"title": "Club 1"}, a={"title": "Club 2"}, goals={"h": "1", "a": "0"},
                   xG={"h": "1.72", "a": "0.33"})
        raw = json.dumps({"dates": [row, {"id": "124", "isResult": False}]}).encode()
        with TemporaryDirectory() as tmp, patch.object(e, "_read", side_effect=[(results(), None), (raw, None)]):
            x = e.refresh_sources(tmp, xg_season="2026-27")
            self.assertEqual(x["status"], "complete")
            self.assertEqual(x["sources"]["understat"]["receipt"]["rows"], 1)
            self.assertFalse(x["sources"]["understat"]["receipt"]["feature_pre_deadline_verified"])
            self.assertFalse(x["paid_actor_called"])
        for broken in (b"<html>We will come back soon</html>",
                       json.dumps({"dates": [row,row]}).encode(),
                       json.dumps({"dates": [{**row, "datetime": "2025-08-15 15:00:00"}]}).encode()):
            with self.subTest(broken=broken[:80]), self.assertRaises(ValueError):
                e.normalize_understat_fixtures(broken, expected_season="2026-27")

    def test_maintenance_does_not_overwrite_or_fall_back(self):
        with TemporaryDirectory() as tmp, patch.object(e, "_read", side_effect=[
                (results(), None), (b"<html>We will come back soon</html>", None)]), \
                patch.object(e, "run_apify") as billed:
            x = e.refresh_sources(tmp, xg_season="2026-27")
            self.assertEqual(x["status"], "incomplete")
            self.assertEqual(x["sources"]["football_data"]["status"], "verified")
            self.assertEqual(x["sources"]["understat"]["status"], "unavailable")
            self.assertFalse((Path(tmp) / "understat").exists())
            billed.assert_not_called()

    def test_csv_market_and_stats_are_optional_and_form_excludes_cutoff_day(self):
        raw = results().replace(b",B365H", b",B365H,HS,HST,AvgH,AvgD,AvgA,AvgCH,AvgCD,AvgCA")
        raw = raw.replace(b",1.55", b",1.55,11,5,2.7,3.1,3.2,2.8,3.3,3.4")
        rows = e.normalize_outcomes_2526(raw)
        self.assertEqual(rows[0]["match_stats"]["home_shots_on_target"], 5)
        self.assertIsNone(rows[0]["match_stats"]["away_corners"])
        self.assertEqual(rows[0]["archived_market_average"]["closing"]["home"], 2.8)
        self.assertFalse(rows[0]["archived_market_average"]["observation_time_verified"])
        self.assertEqual(e.recent_result_form(rows,"Club0",before_date="2025-11-01")["matches"],0)
        self.assertEqual(e.recent_result_form(rows,"Club0",before_date="2025-11-02")["matches"],5)

    def test_understat_player_per90_and_assigned_match_shots(self):
        p = dict(id="123",player_name="Example",team_title="Club 1, Club 2",time="180",
                 games="4",xG="1.2",xA=".4",npxG="1.0")
        # This mirrors the documented numeric form with a leading zero.
        p["xA"] = "0.4"
        r = e.normalize_understat_players(json.dumps({"players":[p]}).encode())[0]
        self.assertEqual(r["xg_per90"], .6)
        self.assertEqual(r["xa_per90"], .2)
        self.assertEqual(r["provider_team_label"],"Club 1, Club 2")
        s = dict(id="12345",match_id="910",minute="10",X="0.85",Y="0.6",xG="0.27",
                 situation="OpenPlay",shotType="RightFoot",result="MissedShots")
        raw = json.dumps({"shots":{"h":[s],"a":[]}}).encode()
        self.assertEqual(e.normalize_understat_shots(raw,match_id=910)[0]["body_part"],"RightFoot")
        with self.assertRaisesRegex(ValueError,"wrong Understat"):
            e.normalize_understat_shots(raw,match_id=911)

    def test_bigballs_saved_payload_has_no_network_or_paid_fields(self):
        with TemporaryDirectory() as tmp, patch.object(e, "_read") as mock:
            f=Path(tmp)/"free.json"
            f.write_text(json.dumps({"data":{"home":{"team_id":"club_1","total_shots":13,
                                                 "expected_goals":2.1},"away":None}}))
            opts=dict(match_id="test_match",expected_season="2026-27",observed_at="2026-12-08T10:00:00Z")
            with self.assertRaisesRegex(ValueError,"rights"):
                e.import_bigballs_statistics(tmp,f,rights_verified=False,**opts)
            rec=e.import_bigballs_statistics(tmp,f,rights_verified=True,**opts)
            d=json.loads((Path(tmp)/rec["research_sha256"]/"research.json").read_bytes())
            self.assertEqual(d["rows"][0]["total_shots"],13)
            self.assertNotIn("expected_goals",d["rows"][0])
            mock.assert_not_called()

    def test_pitchapi_saved_match_is_local_and_provider_identifiers_remain_separate(self):
        shot = dict(id="s_b",player={"id":"p_c"},team_id="t_d",x=94,y=34,expected_goals=.75)
        payload = {"data":{"match_id":"m_a","periods":[{"period":"FIRST_HALF","shots":[shot]}]}}
        src = "https://api.pitchapi.dev/v1/matches/m_a/shots"
        with TemporaryDirectory() as tmp, patch.object(e,"_read") as mock:
            path=Path(tmp)/"pitch.json"
            path.write_text(json.dumps(payload))
            x=e.import_pitch_shots(tmp,path,source_url=src,expected_season="2026-27",
                                   observed_at="2026-12-08T10:00:00Z")
            self.assertEqual(x["rows"],1)
            self.assertFalse(x["feature_pre_deadline_verified"])
            mock.assert_not_called()
