from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import csv
import io
import unittest

from fpl_vortex_core.ingestion.official_team_feed import checked_response
from fpl_vortex_core.ingestion.settled_player_lines import fixture_lines
from fpl_vortex_core.publishing import player_statistics as p


def sample():
    now = datetime(2026, 8, 18, 8, tzinfo=timezone.utc)
    rounds = [dict(id=i, deadline_time=(now+timedelta(days=7*i-10)).isoformat(),
                   is_next=i==2, finished=i==1, data_checked=i==1) for i in range(1, 39)]
    clubs = [dict(id=i, short_name=str(i)) for i in range(1, 21)]
    base = dict.fromkeys(p.TOTALS, 0)
    stats = dict(base, minutes=120, starts=1, expected_goals="0.47", expected_assists="0.20",
                 expected_goal_involvements="0.67", total_points=7, bonus=2, defensive_contribution=17, bps=-2)
    player = dict(stats, id=1, code=111, web_name="=Example", team=1, element_type=2, status="a",
                  photo="111.jpg", chance_of_playing_next_round=None, price_change_percent="-103",
                  selected_by_percent="12.1", now_cost=54, cost_change_start=-1, transfers_in_event=200,
                  transfers_out_event=95, transfers_in=800, transfers_out=990)
    bench = dict(player, **base)
    bench.update(id=2, code=112, web_name="Bench", element_type=1)
    fixt = [dict(id=100*h+a, team_h=h, team_a=a, event=2+(h+a)%10, started=False,
                 finished=False, kickoff_time=None, team_h_score=None, team_a_score=None,
                 team_h_difficulty=3, team_a_difficulty=2)
            for h in range(1, 21) for a in range(1, 21) if h!=a]
    for fixture in fixt:
        if fixture["id"] in (102,103):
            fixture.update(event=1, started=True, finished=True, team_h_score=1, team_a_score=0)
    explained = [dict(fixture=102, stats=[dict(identifier="minutes", value=90, points=2),
                                          dict(identifier="defensive_contribution", value=11, points=2)]),
                 dict(fixture=103, stats=[dict(identifier="minutes", value=30, points=1),
                                          dict(identifier="bonus", value=2, points=2)])]
    history = {1:{"elements":[dict(id=1, stats=stats, explain=explained)]}}
    return dict(events=rounds, teams=clubs, elements=[player,bench]), fixt, history, now


class TestPlayerStatistics(unittest.TestCase):
    def build(self, mutate=lambda b,f,h: None):
        b,f,h,now = sample()
        mutate(b,f,h)
        return p.reconcile(b,f,h,observed=now)

    def test_dgw_counts_and_live_market(self):
        doc = self.build()
        player, bench = doc["players"]
        self.assertEqual((player["totals"]["appearances"],player["totals"]["starts"]), (2,1))
        self.assertEqual((player["minutes_per_appearance"],player["defcon_hit_pct"]), (60,50))
        self.assertEqual(player["per90"]["total_points"], 5.25)
        self.assertEqual(player["per90"]["bps"], -1.5)
        self.assertEqual(player["net_transfers_event"],105)
        self.assertEqual(player["net_transfers_season"],-190)
        self.assertEqual(player["price_pressure_pct"],-103)
        self.assertAlmostEqual(player["season_price_delta_pct"],-100/55,places=5)
        self.assertIsNone(bench["per90"]["total_points"])
        self.assertIsNone(bench["defcon_hit_pct"])
        self.assertIsNone(player["totals"]["shots"])
        self.assertIsNone(player["chance_of_playing_next_round_pct"])
        self.assertEqual([w["gameweek"] for w in player["next_five_gameweeks"]],[2,3,4,5,6])
        self.assertEqual(doc["metadata"]["season_reconciled_values"],2*len(p.TOTALS))

    def test_finite_market_fields_and_integer_types(self):
        for name, value in (("now_cost",0),("now_cost",True),("selected_by_percent","NaN"),
                            ("price_change_percent","Infinity"),("transfers_in_event",-1),
                            ("chance_of_playing_next_round",101)):
            with self.subTest(name=name, value=value):
                with self.assertRaises(ValueError):
                    self.build(lambda b,f,h: b["elements"][0].update({name:value}))

    def test_source_mismatch_and_duplicate_identity(self):
        with self.assertRaisesRegex(ValueError, "season/event"):
            self.build(lambda b,f,h: b["elements"][0].update(total_points=8))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.build(lambda b,f,h: b["elements"].append(deepcopy(b["elements"][0])))
        with self.assertRaisesRegex(ValueError, "stable"):
            self.build(lambda b,f,h: b["elements"][1].update(code=111))

    def test_live_isolation_preserves_historical_totals(self):
        def mutate(b,f,h):
            # An unsettled fixture in the first deadline-passed round:
            b["events"][1]["deadline_time"] = "2026-08-17T08:00:00+00:00"
            b["events"][1]["is_next"] = False
            b["events"][2]["is_next"] = True
            f[-1].update(event=2, started=True)
            b["elements"][0]["total_points"] = 8
        d = self.build(mutate)
        self.assertEqual(d["players"][0]["totals"]["total_points"],7)
        self.assertEqual(d["metadata"]["season_live_reconciliation"],"bounded_unsettled_matches")
        self.assertEqual(d["metadata"]["unfinished_gameweeks"],[2])

    def test_missing_and_corrupt_history(self):
        with self.assertRaisesRegex(ValueError, "coverage"):
            self.build(lambda b,f,h: h.clear())
        with self.assertRaisesRegex(ValueError, "wrong-gameweek"):
            self.build(lambda b,f,h: h[1]["elements"][0]["explain"][0].update(fixture=104))
        with self.assertRaisesRegex(ValueError, "does not reconcile"):
            self.build(lambda b,f,h: h[1]["elements"][0]["explain"][0]["stats"][0].update(points=3))
        with self.assertRaisesRegex(ValueError, "bonus explanation"):
            self.build(lambda b,f,h: h[1]["elements"][0]["stats"].update(bonus=0))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.build(lambda b,f,h: h[1]["elements"][0]["explain"].append(
                h[1]["elements"][0]["explain"][0]))

    def test_midweek_missing_player_history_fails_even_when_fixtures_covered(self):
        def mutate(b,f,h):
            b["events"][1].update(deadline_time="2026-08-17T08:00:00+00:00", is_next=False)
            b["events"][2]["is_next"]=True
            f[-1].update(event=2, started=True)
            player=h[1]["elements"].pop()
            for match in player["explain"]:
                match["stats"]=[dict(identifier="minutes",value=0,points=0)]
            h[1]["elements"].append(dict(id=2,stats=dict.fromkeys(p.TOTALS,0),explain=player["explain"]))
        with self.assertRaisesRegex(ValueError,"cannot reconcile"):
            self.build(mutate)

    def test_rolling_form_zero_and_variance(self):
        base=dict(minutes=90, expected_goal_involvements=0)
        hist={g:dict(base,total_points=i) for g,i in [(1,0),(2,4),(4,8)]}
        result=p.form_by_event(hist,[1,2,3,4])
        self.assertEqual(result["last_3_observations"],2)
        self.assertEqual(result["last_3_points_per_observed_gw"],6)
        self.assertAlmostEqual(result["points_population_variance"],32/3,places=5)
        self.assertGreater(result["points_ewma"],4)
        self.assertIsNone(p.form_by_event({},[])["points_ewma"])

    def test_live_clock_strict_historical_separate(self):
        now=datetime.now(timezone.utc)
        source=(b'{}',now,now-timedelta(hours=2))
        with self.assertRaisesRegex(ValueError, "stale"):
            checked_response(lambda x:source,"bootstrap-static/",now=now)
        self.assertEqual(checked_response(lambda x:source,"event/1/live/",now=now,max_age=p.HISTORY_MAX_AGE),source)

    def test_export_readback_and_tamper(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)
            pointer=p.export(self.build(),path)
            self.assertEqual(p.verify_export(path)["metadata"]["player_count"],2)
            bundle=path/pointer["bundle_sha256"]
            sheet=bundle/"player_statistics.csv"
            parsed=list(csv.DictReader(io.StringIO(sheet.read_text())))
            self.assertEqual(parsed[0]["player"],"'=Example")
            bad=self.build()
            bad["players"][0]["per90"]["bps"]=float("nan")
            with self.assertRaises(ValueError):
                p.export(bad,path)
            self.assertEqual(p.verify_export(path)["metadata"]["player_count"],2)
            sheet.write_text("changed")
            with self.assertRaisesRegex(ValueError,"integrity"):
                p.verify_export(path)

    def test_invalid_official_line_awards(self):
        for score in (-1,1,3,True):
            rows=[dict(fixture=1,stats=[dict(identifier="minutes",value=90,points=2),
                       dict(identifier="defensive_contribution",value=10,points=score)])]
            with self.assertRaises(ValueError):
                list(fixture_lines(rows,{1:{"event":1}},1))
