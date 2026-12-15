"""Past xG uses matched, officially settled fixtures and proven pre-match quotes."""
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from fpl_vortex_core.market_reference.config import load
from fpl_vortex_core.market_reference.market_comparison import closing_rates, compare
from fpl_vortex_core.market_reference.temporal import Snapshots

NOW = datetime(2026, 12, 15, tzinfo=timezone.utc)
BEFORE = "2026-12-12T11:00:00Z"
KICKOFF = "2026-12-12T15:00:00Z"
TEAMS = [dict(id=1, name="Alpha", short_name="ALP"), dict(id=2, name="Beta", short_name="BET")]
EVENTS = [dict(id=15, deadline_time="2026-12-12T12:00:00Z", finished=True, data_checked=True)]
GAME = dict(id=41, event=15, team_h=1, team_a=2, kickoff_time=KICKOFF,
            finished=True, started=True, team_h_score=1, team_a_score=0)
ACTUAL = dict(home=1, away=2, kickoff=KICKOFF, home_goals=1, away_goals=0, home_xg=3.0, away_xg=0.1)


def snapshot(store, time=BEFORE):
    odds = [dict(home_team="Alpha", away_team="Beta", commence_time=KICKOFF,
                 bookmakers=[dict(key="test", last_update=time,
                                  markets=[dict(key="h2h", outcomes=[
                                      dict(name="Alpha", price=2.1),
                                      dict(name="Draw", price=3.4),
                                      dict(name="Beta", price=3.6)])])])]
    return store.record("market_odds", odds, "https://example.com/odds", time, time)


class MarketComparisonTests(TestCase):
    def replay(self, root, *, games=None, actuals=None, events=None):
        return compare(TEAMS, EVENTS if events is None else events,
                       [GAME] if games is None else games,
                       [ACTUAL] if actuals is None else actuals, root, NOW, load(), str.lower)

    def test_predeadline_receipt_and_same_actual_fixture(self):
        with TemporaryDirectory() as root:
            store = Snapshots(Path(root))
            receipt = snapshot(store)
            snapshot(store, "2026-12-12T15:30:00Z")
            results = self.replay(store)
        self.assertEqual((results["covered"], results["expected"]), (1, 1))
        self.assertGreater(results["deltas"]["1"], 0)
        self.assertLess(results["deltas"]["2"], 0)
        self.assertEqual(results["matches"][0]["receipt_id"], receipt["receipt_id"])

    def test_unsettled_wrong_score_duplicate_or_unverified_do_not_fill_zero(self):
        with TemporaryDirectory() as root:
            store = Snapshots(Path(root))
            raw = snapshot(store, "2026-12-12T12:30:00Z")
            self.assertEqual(self.replay(store)["deltas"], {})
            self.assertIsNone(self.replay(store, events=[dict(EVENTS[0], data_checked=False)])["gameweek"])
            snapshot(store)
            self.assertEqual(self.replay(store, actuals=[dict(ACTUAL, home_goals=2)])["deltas"], {})
            self.assertEqual(self.replay(store, actuals=[ACTUAL, ACTUAL])["deltas"], {})
            self.assertEqual(self.replay(store, actuals=[dict(ACTUAL, home_xg=float("inf"))])["deltas"], {})
            self.assertEqual(self.replay(store, games=[GAME, dict(GAME, id=42, kickoff_time="2026-12-13T15:00:00Z")])["deltas"], {})

    def test_complete_closing_source_prefers_consistent_closing_baseline(self):
        raw = ("Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,AvgCH,AvgCD,AvgCA,AvgC>2.5,AvgC<2.5\n"
               "E0,12/12/2026,15:00,Alpha,Beta,1,0,2.1,3.4,3.6,1.9,2.0\n").encode()
        self.assertEqual(set(closing_rates(raw, TEAMS, [GAME], load(), str.lower)), {41})
        wrong = raw.replace(b"15:00", b"15:05")
        self.assertEqual(closing_rates(wrong, TEAMS, [GAME], load(), str.lower), {})
        with TemporaryDirectory() as root:
            store = Snapshots(Path(root))
            snapshot(store)
            seen = []
            def download(url):
                seen.append(url)
                return raw
            result = compare(TEAMS, EVENTS, [GAME], [ACTUAL], store, NOW, load(), str.lower, closing=download)
        self.assertEqual(seen, ["https://www.football-data.co.uk/mmz4281/2627/E0.csv"])
        self.assertEqual(result["source"], "Football-Data.co.uk closing consensus")
        self.assertEqual(len(result["deltas"]), 2)


    def test_master_hub_adapter_keeps_market_and_actual_distinct(self):
        from fpl_vortex_core.market_reference.hub import build
        raw = ("Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,AvgCH,AvgCD,AvgCA,AvgC>2.5,AvgC<2.5\n"
               "E0,12/12/2026,15:00,Alpha,Beta,1,0,2.1,3.4,3.6,1.9,2.0\n").encode()
        club = {"metadata":{"season":"2026-27","observed_xg":{"provider":"test",
                "source_tree":"source","source_files_sha256":{}}},
                "match_observations":[dict(fixture_id=41,gameweek=15,provider_confirmed=True,
                    settlement="settled",home_team_id=1,away_team_id=2,kickoff_utc=KICKOFF,
                    home_goals=1,away_goals=0,home_xg=3.,away_xg=.1)]}
        result=build(dict(teams=TEAMS,events=EVENTS),[GAME],club,now=NOW,closing_load=lambda url:raw)
        original=compare(TEAMS,EVENTS,[GAME],[ACTUAL],None,NOW,load(),str.lower,closing=lambda url:raw)
        self.assertEqual(result["deltas"],original["deltas"])
        self.assertEqual(result["metadata"]["source_status"],"complete")
        self.assertEqual(result["covered"],1)
        home,away=result["teams"]
        self.assertAlmostEqual(home["attack_vs_market"],home["observed_xg"]-home["market_xg"])
        self.assertAlmostEqual(home["defence_vs_market"],home["market_xgc"]-home["observed_xgc"])
        self.assertAlmostEqual(home["defence_vs_market"],-away["attack_vs_market"])
        self.assertAlmostEqual(away["defence_vs_market"],-home["attack_vs_market"])
        def fail(url):
            raise TimeoutError("offline")
        missing=build(dict(teams=TEAMS,events=EVENTS),[GAME],club,now=NOW,closing_load=fail)
        self.assertEqual(missing["deltas"],{})
        self.assertIsNone(missing["teams"][0]["market_xg"])
        self.assertEqual(missing["metadata"]["closing_status"],"unavailable")
        self.assertEqual(missing["metadata"]["source_status"],"unavailable")
