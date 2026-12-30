from datetime import datetime, timedelta, timezone
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from urllib.error import HTTPError, URLError

from fpl_vortex_core.team_math.dixon_coles import DEFAULT_RHO
from fpl_vortex_core.team_math.fetch_odds_api import (
    build_snapshot, consensus_probabilities, dixon_coles_market, match_event,
    official_team_index, run_fetch, solve_implied_lambdas, upcoming_official_fixtures)
from fpl_vortex_core.team_math.odds_ingest import validate_snapshot


NOW = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
KICKOFF = datetime(2026, 12, 26, 15, 0, tzinfo=timezone.utc)


def _teams():
    return [
        dict(id=1, name="Arsenal", short_name="ARS"),
        dict(id=2, name="Chelsea", short_name="CHE"),
        dict(id=15, name="Man City", short_name="MCI"),
        dict(id=16, name="Man Utd", short_name="MUN"),
        dict(id=18, name="Nott'm Forest", short_name="NFO"),
        dict(id=19, name="Spurs", short_name="TOT"),
    ]


def _bootstrap():
    return dict(teams=_teams())


def _fixtures():
    return [
        dict(id=201, team_h=1, team_a=2, kickoff_time=KICKOFF.isoformat().replace("+00:00", "Z"),
             finished=False),
        dict(id=202, team_h=15, team_a=16, kickoff_time=(KICKOFF + timedelta(hours=2)).isoformat().replace("+00:00", "Z"),
             finished=False),
        dict(id=203, team_h=18, team_a=19, kickoff_time=(KICKOFF + timedelta(days=1)).isoformat().replace("+00:00", "Z"),
             finished=False),
    ]


def _fair_prices(lam_home, lam_away):
    market = dixon_coles_market(lam_home, lam_away, DEFAULT_RHO)
    return dict(
        home=1.0 / market["home"],
        draw=1.0 / market["draw"],
        away=1.0 / market["away"],
        over=1.0 / market["over"],
        under=1.0 / market["under"],
        market=market,
    )


def _event(home, away, kickoff, lam_home, lam_away, *, include_totals=True, shift=None):
    prices = _fair_prices(lam_home, lam_away)
    start = kickoff if shift is None else kickoff + shift
    markets = [dict(key="h2h", outcomes=[
        dict(name=home, price=prices["home"]),
        dict(name="Draw", price=prices["draw"]),
        dict(name=away, price=prices["away"]),
    ])]
    if include_totals:
        markets.append(dict(key="totals", outcomes=[
            dict(name="Over", price=prices["over"], point=2.5),
            dict(name="Under", price=prices["under"], point=2.5),
        ]))
    return dict(
        home_team=home, away_team=away,
        commence_time=start.isoformat().replace("+00:00", "Z"),
        bookmakers=[dict(key="pinnacle", markets=markets)],
    )


class FetchOddsApiTests(unittest.TestCase):
    def test_strict_team_matching_accepts_aliases_and_rejects_guesses(self):
        index = official_team_index(_teams())
        official = upcoming_official_fixtures(_bootstrap(), _fixtures(), now=NOW)
        matched = match_event(
            dict(home_team="Manchester City", away_team="Manchester United",
                 commence_time=(KICKOFF + timedelta(hours=2)).isoformat().replace("+00:00", "Z")),
            official, index)
        self.assertEqual(matched["fixture_id"], 202)
        unmatched = match_event(
            dict(home_team="Manchester City", away_team="Unknown FC",
                 commence_time=(KICKOFF + timedelta(hours=2)).isoformat().replace("+00:00", "Z")),
            official, index)
        self.assertIsNone(unmatched)
        wrong_window = match_event(
            dict(home_team="Arsenal", away_team="Chelsea",
                 commence_time=(KICKOFF + timedelta(hours=8)).isoformat().replace("+00:00", "Z")),
            official, index)
        self.assertIsNone(wrong_window)
        swapped = match_event(
            dict(home_team="Chelsea", away_team="Arsenal",
                 commence_time=KICKOFF.isoformat().replace("+00:00", "Z")),
            official, index)
        self.assertIsNone(swapped)

    def test_devig_consensus_recovers_implied_lambdas(self):
        event = _event("Arsenal", "Chelsea", KICKOFF, 1.70, 1.05)
        consensus = consensus_probabilities(event)
        self.assertIsNotNone(consensus)
        solved = solve_implied_lambdas(consensus)
        self.assertAlmostEqual(solved["implied_lambda_home"], 1.70, delta=0.08)
        self.assertAlmostEqual(solved["implied_lambda_away"], 1.05, delta=0.08)
        snapshot = build_snapshot(
            [event, _event("Made Up", "Chelsea", KICKOFF, 1.2, 1.2)],
            _bootstrap(), _fixtures(), observed_at=NOW, now=NOW)
        self.assertEqual(snapshot["matched_fixture_count"], 1)
        self.assertEqual(snapshot["unmatched_event_count"], 1)
        markets = validate_snapshot(snapshot)
        self.assertIn(201, markets)
        self.assertGreater(markets[201]["implied_lambda_home"], 0)
        self.assertEqual(snapshot["provider"], "the-odds-api:soccer_epl")
        self.assertEqual(snapshot["observed_at"], NOW.isoformat())

    def test_incomplete_totals_are_not_fabricated(self):
        event = _event("Arsenal", "Chelsea", KICKOFF, 1.4, 1.1, include_totals=False)
        snapshot = build_snapshot([event], _bootstrap(), _fixtures(), observed_at=NOW, now=NOW)
        self.assertEqual(snapshot["matched_fixture_count"], 0)
        self.assertEqual(snapshot["unmatched"][0]["reason"], "incomplete_h2h_or_totals_market")

    def test_soft_fail_when_key_missing_or_http_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "validated_snapshot.json"
            missing = StringIO()
            result = run_fetch(output=output, api_key="", stdout=missing)
            self.assertEqual(result["status"], "NO_ODDS_API_KEY")
            self.assertFalse(output.exists())
            self.assertIn("NO_ODDS_API_KEY", missing.getvalue())
            from fpl_vortex_core.team_math.odds_ingest import load_validated_markets
            markets = load_validated_markets(Path(tmp))
            self.assertIsNone(markets["markets"])
            self.assertEqual(markets["market_odds_status"], "NO_ODDS_API_KEY")

            def boom(_key):
                raise HTTPError("https://api.the-odds-api.com", 429, "rate limited", hdrs=None, fp=None)

            limited = StringIO()
            result = run_fetch(output=output, api_key="secret", odds_loader=boom, stdout=limited)
            self.assertFalse(result["wrote"])
            self.assertFalse(output.exists())
            self.assertIn("rate limited", limited.getvalue())

            def network(_key):
                raise URLError("offline")

            failed = StringIO()
            result = run_fetch(output=output, api_key="secret", odds_loader=network, stdout=failed)
            self.assertFalse(result["wrote"])
            self.assertFalse(output.exists())
            self.assertIn("URLError", failed.getvalue())

    def test_successful_mocked_fetch_writes_validated_snapshot(self):
        events = [_event("Arsenal", "Chelsea", KICKOFF, 1.55, 1.10)]

        def odds_loader(_key):
            return events

        def official_loader(route):
            payload = _bootstrap() if route.startswith("bootstrap") else _fixtures()
            return json.dumps(payload).encode(), NOW, NOW

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "exports/market_odds/validated_snapshot.json"
            log = StringIO()
            result = run_fetch(output=output, api_key="secret", odds_loader=odds_loader,
                               official_loader=official_loader, now=NOW, stdout=log)
            self.assertTrue(result["wrote"])
            self.assertEqual(result["matched_fixture_count"], 1)
            written = json.loads(output.read_text(encoding="utf-8"))
            validate_snapshot(written)
            self.assertEqual(written["matched_fixture_count"], 1)
            self.assertEqual(written["fixtures"][0]["fixture_id"], 201)
