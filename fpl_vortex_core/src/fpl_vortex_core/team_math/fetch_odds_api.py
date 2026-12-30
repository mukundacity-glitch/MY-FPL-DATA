"""Fetch live EPL bookmaker odds and write a validated snapshot.

The live forecast never fabricates unmatched fixtures or implied rates. A
missing key, rate limit, or HTTP failure prints a diagnostic and exits 0
without writing an invalid snapshot.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from math import isfinite
import json
import os
from pathlib import Path
import sys
import tempfile
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from ..ingestion.official_team_feed import fetch as fetch_official
from .dixon_coles import DEFAULT_RHO, score_matrix
from .odds_ingest import odds_api_key, validate_snapshot

ODDS_URL = "https://api.the-odds-api.com/v4/sports/soccer_epl/odds/"
PROVIDER = "the-odds-api:soccer_epl"
KICKOFF_WINDOW = timedelta(hours=3)
MAX_SOLVE_RESIDUAL = 0.04
REGIONS = "uk,eu"
MARKETS = "h2h,totals"

# Verified Odds API / full-club spellings mapped onto current official FPL names.
# Matching still requires the official roster; unknown names are never guessed.
TEAM_ALIASES = {
    "manchester city": "Man City",
    "manchester united": "Man Utd",
    "man united": "Man Utd",
    "newcastle united": "Newcastle",
    "tottenham hotspur": "Spurs",
    "tottenham": "Spurs",
    "nottingham forest": "Nott'm Forest",
    "nottm forest": "Nott'm Forest",
    "brighton and hove albion": "Brighton",
    "brighton & hove albion": "Brighton",
    "west ham united": "West Ham",
    "wolverhampton wanderers": "Wolves",
    "wolverhampton": "Wolves",
    "afc bournemouth": "Bournemouth",
    "leeds united": "Leeds",
    "sunderland afc": "Sunderland",
    "leicester city": "Leicester",
    "crystal palace fc": "Crystal Palace",
    "fulham fc": "Fulham",
    "coventry": "Coventry City",
    "ipswich": "Ipswich Town",
    "hull": "Hull City",
}


def _fold(name):
    if not isinstance(name, str) or not name.strip():
        return ""
    return " ".join(name.replace("&", " and ").replace("'", "").lower().split())


def official_team_index(teams):
    """Map folded official names and verified aliases to FPL team ids."""
    index = {}
    official = {}
    for team in teams:
        team_id = team.get("id")
        name = team.get("name")
        if type(team_id) is not int or team_id <= 0 or not isinstance(name, str) or not name.strip():
            raise ValueError("Invalid official FPL team identity")
        official[name] = team_id
        for label in (name, team.get("short_name"), team.get("full_name")):
            folded = _fold(label) if isinstance(label, str) else ""
            if not folded:
                continue
            previous = index.get(folded)
            if previous is not None and previous != team_id:
                raise ValueError("Ambiguous official FPL team name")
            index[folded] = team_id
    for alias, canonical in TEAM_ALIASES.items():
        team_id = official.get(canonical)
        if team_id is None:
            continue
        folded = _fold(alias)
        previous = index.get(folded)
        if previous is not None and previous != team_id:
            raise ValueError("Ambiguous Odds API team alias")
        index[folded] = team_id
        canonical_folded = _fold(canonical)
        if canonical_folded:
            index.setdefault(canonical_folded, team_id)
    return index


def resolve_team(name, index):
    folded = _fold(name)
    if not folded:
        return None
    if folded in index:
        return index[folded]
    alias = TEAM_ALIASES.get(folded) or TEAM_ALIASES.get(name.strip().lower() if isinstance(name, str) else "")
    if alias:
        return index.get(_fold(alias))
    return None


def _instant(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Missing timestamp")
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.utcoffset() is None:
        raise ValueError("Timestamp missing timezone")
    return stamp.astimezone(timezone.utc)


def upcoming_official_fixtures(bootstrap, fixtures, *, now=None):
    now = now or datetime.now(timezone.utc)
    teams = {int(team["id"]): team for team in bootstrap["teams"]}
    rows = []
    for fixture in fixtures:
        if fixture.get("finished") is True:
            continue
        kickoff = fixture.get("kickoff_time")
        if not kickoff:
            continue
        home_id, away_id = fixture.get("team_h"), fixture.get("team_a")
        fixture_id = fixture.get("id")
        if (type(fixture_id) is not int or fixture_id <= 0
                or home_id not in teams or away_id not in teams or home_id == away_id):
            continue
        start = _instant(kickoff)
        if start < now - timedelta(minutes=15):
            continue
        rows.append(dict(
            fixture_id=fixture_id,
            home_team_id=home_id,
            away_team_id=away_id,
            home_name=teams[home_id]["name"],
            away_name=teams[away_id]["name"],
            kickoff_time=start,
        ))
    return rows


def match_event(event, official_rows, index):
    """Return the unique official fixture for an Odds API event, or None."""
    home_id = resolve_team(event.get("home_team"), index)
    away_id = resolve_team(event.get("away_team"), index)
    if home_id is None or away_id is None or home_id == away_id:
        return None
    try:
        commence = _instant(event.get("commence_time"))
    except (TypeError, ValueError):
        return None
    matches = [
        row for row in official_rows
        if row["home_team_id"] == home_id and row["away_team_id"] == away_id
        and abs(row["kickoff_time"] - commence) <= KICKOFF_WINDOW
    ]
    if len(matches) != 1:
        return None
    return matches[0]


def _decimal(price):
    return type(price) in (int, float) and isfinite(price) and price > 1


def multiplicative_devig(prices):
    implied = {name: 1.0 / price for name, price in prices.items()}
    overround = sum(implied.values())
    if overround <= 0:
        raise ValueError("Invalid overround")
    return {name: value / overround for name, value in implied.items()}


def _h2h_prices(market, home_name, away_name):
    if not isinstance(market, dict) or market.get("key") != "h2h":
        return None
    prices = {}
    for outcome in market.get("outcomes") or []:
        name, price = outcome.get("name"), outcome.get("price")
        if not _decimal(price) or not isinstance(name, str):
            return None
        prices[name] = float(price)
    required = {home_name, away_name, "Draw"}
    if set(prices) != required:
        return None
    fair = multiplicative_devig(prices)
    return dict(home=fair[home_name], draw=fair["Draw"], away=fair[away_name])


def _totals_prices(market, *, line=2.5):
    if not isinstance(market, dict) or market.get("key") != "totals":
        return None
    prices = {}
    for outcome in market.get("outcomes") or []:
        name, price, point = outcome.get("name"), outcome.get("price"), outcome.get("point")
        if name not in ("Over", "Under") or not _decimal(price):
            continue
        if type(point) not in (int, float) or abs(float(point) - line) > 1e-9:
            continue
        if name in prices:
            return None
        prices[name] = float(price)
    if set(prices) != {"Over", "Under"}:
        return None
    fair = multiplicative_devig(prices)
    return dict(over=fair["Over"], under=fair["Under"])


def consensus_probabilities(event):
    """Average per-bookmaker multiplicative-devigged 1X2 and 2.5 totals."""
    home_name, away_name = event.get("home_team"), event.get("away_team")
    samples = []
    for book in event.get("bookmakers") or []:
        markets = {row.get("key"): row for row in book.get("markets") or [] if isinstance(row, dict)}
        h2h = _h2h_prices(markets.get("h2h"), home_name, away_name)
        totals = _totals_prices(markets.get("totals"))
        if h2h and totals:
            samples.append({**h2h, **totals})
    if not samples:
        return None
    keys = ("home", "draw", "away", "over", "under")
    averaged = {key: sum(row[key] for row in samples) / len(samples) for key in keys}
    total_1x2 = averaged["home"] + averaged["draw"] + averaged["away"]
    total_ou = averaged["over"] + averaged["under"]
    if total_1x2 <= 0 or total_ou <= 0:
        return None
    return dict(
        home=averaged["home"] / total_1x2,
        draw=averaged["draw"] / total_1x2,
        away=averaged["away"] / total_1x2,
        over=averaged["over"] / total_ou,
        under=averaged["under"] / total_ou,
        bookmakers=len(samples),
    )


def dixon_coles_market(lam_home, lam_away, rho=DEFAULT_RHO):
    matrix, rho = score_matrix(lam_home, lam_away, rho)
    home = draw = away = over = 0.0
    for i, row in enumerate(matrix):
        for j, mass in enumerate(row):
            if i > j:
                home += mass
            elif i == j:
                draw += mass
            else:
                away += mass
            if i + j >= 3:
                over += mass
    total = home + draw + away
    return dict(home=home / total, draw=draw / total, away=away / total,
                over=over, under=1.0 - over, rho=rho)


def _residual(probs, target):
    return ((probs["home"] - target["home"]) ** 2
            + (probs["draw"] - target["draw"]) ** 2
            + (probs["away"] - target["away"]) ** 2
            + (probs["over"] - target["over"]) ** 2)


def solve_implied_lambdas(target, *, rho=DEFAULT_RHO):
    """Recover Dixon-Coles lambdas that match consensus 1X2 and 2.5 totals."""
    best = None
    home = 0.20
    while home <= 3.80:
        away = 0.20
        while away <= 3.80:
            probs = dixon_coles_market(home, away, rho)
            score = _residual(probs, target)
            if best is None or score < best[0]:
                best = (score, home, away)
            away += 0.10
        home += 0.10
    _, lam_home, lam_away = best
    step = 0.05
    for _ in range(8):
        improved = True
        while improved:
            improved = False
            for d_home, d_away in ((step, 0), (-step, 0), (0, step), (0, -step),
                                   (step, step), (step, -step), (-step, step), (-step, -step)):
                cand_home = lam_home + d_home
                cand_away = lam_away + d_away
                if not (0.05 <= cand_home <= 5.0 and 0.05 <= cand_away <= 5.0):
                    continue
                score = _residual(dixon_coles_market(cand_home, cand_away, rho), target)
                if score + 1e-15 < best[0]:
                    best = (score, cand_home, cand_away)
                    lam_home, lam_away = cand_home, cand_away
                    improved = True
        step /= 2
    residual = best[0] ** 0.5
    if residual > MAX_SOLVE_RESIDUAL:
        raise ValueError("Market probabilities did not yield stable implied lambdas")
    return dict(implied_lambda_home=float(lam_home), implied_lambda_away=float(lam_away),
                residual=residual)


def build_snapshot(events, bootstrap, fixtures, *, observed_at=None, now=None):
    observed_at = observed_at or datetime.now(timezone.utc)
    index = official_team_index(bootstrap["teams"])
    official_rows = upcoming_official_fixtures(bootstrap, fixtures, now=now)
    matched = []
    unmatched = []
    used_ids = set()
    for event in events:
        official = match_event(event, official_rows, index)
        if official is None:
            unmatched.append(dict(home_team=event.get("home_team"),
                                  away_team=event.get("away_team"),
                                  commence_time=event.get("commence_time"),
                                  reason="no_strict_official_fixture_match"))
            continue
        if official["fixture_id"] in used_ids:
            unmatched.append(dict(home_team=event.get("home_team"),
                                  away_team=event.get("away_team"),
                                  commence_time=event.get("commence_time"),
                                  reason="duplicate_official_fixture_match"))
            continue
        consensus = consensus_probabilities(event)
        if consensus is None:
            unmatched.append(dict(home_team=event.get("home_team"),
                                  away_team=event.get("away_team"),
                                  commence_time=event.get("commence_time"),
                                  reason="incomplete_h2h_or_totals_market"))
            continue
        try:
            solved = solve_implied_lambdas(consensus)
        except ValueError as exc:
            unmatched.append(dict(home_team=event.get("home_team"),
                                  away_team=event.get("away_team"),
                                  commence_time=event.get("commence_time"),
                                  reason=str(exc)))
            continue
        used_ids.add(official["fixture_id"])
        matched.append(dict(
            fixture_id=official["fixture_id"],
            home_team=official["home_name"],
            away_team=official["away_name"],
            kickoff_time=official["kickoff_time"].isoformat(),
            implied_lambda_home=solved["implied_lambda_home"],
            implied_lambda_away=solved["implied_lambda_away"],
            consensus=consensus,
            bookmakers=consensus["bookmakers"],
            provider=PROVIDER,
            observed_at=observed_at.isoformat(),
        ))
    snapshot = dict(
        provider=PROVIDER,
        observed_at=observed_at.isoformat(),
        matched_fixture_count=len(matched),
        unmatched_event_count=len(unmatched),
        fixtures=matched,
        unmatched=unmatched,
    )
    return snapshot


def write_snapshot_atomic(path, snapshot):
    path = Path(path)
    validate_snapshot(snapshot)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(snapshot, indent=2, sort_keys=True, allow_nan=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".odds-", suffix=".json", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    written = json.loads(path.read_text(encoding="utf-8"))
    validate_snapshot(written)
    return written


def fetch_odds_payload(api_key, *, opener=urlopen, timeout=30):
    query = urlencode(dict(regions=REGIONS, markets=MARKETS, oddsFormat="decimal",
                           dateFormat="iso"))
    request = Request(
        ODDS_URL + "?" + query,
        headers={
            "Accept": "application/json",
            "User-Agent": "fpl-data-odds-fetch/1",
            "x-api-key": api_key,
        },
    )
    with opener(request, timeout=timeout) as response:
        raw = response.read(4_000_001)
        status = getattr(response, "status", 200)
    if status == 429:
        raise HTTPError(ODDS_URL, 429, "rate limited", hdrs=None, fp=None)
    if not raw or len(raw) > 4_000_000:
        raise ValueError("Odds API response was empty or oversized")
    payload = json.loads(raw)
    if not isinstance(payload, list):
        raise ValueError("Odds API payload must be a list of events")
    return payload


def load_official_inputs(*, loader=None):
    loader = loader or fetch_official
    boot_raw, _, _ = loader("bootstrap-static/")
    fix_raw, _, _ = loader("fixtures/")
    return json.loads(boot_raw), json.loads(fix_raw)


def run_fetch(*, output, api_key=None, odds_loader=None, official_loader=None,
              now=None, stdout=None):
    stdout = stdout or sys.stdout
    api_key = odds_api_key() if api_key is None else str(api_key).strip()
    if not api_key:
        print("FPL Data odds fetch: NO_ODDS_API_KEY; live forecast continues without a bookmaker snapshot.",
              file=stdout)
        return dict(status="NO_ODDS_API_KEY", wrote=False, matched_fixture_count=0)
    try:
        events = (odds_loader or fetch_odds_payload)(api_key)
        bootstrap, fixtures = load_official_inputs(loader=official_loader)
        snapshot = build_snapshot(events, bootstrap, fixtures, now=now)
        if not snapshot["fixtures"]:
            print("FPL Data odds fetch: no strictly matched official fixtures; snapshot not written.",
                  file=stdout)
            return dict(status="not_used", wrote=False, matched_fixture_count=0,
                        unmatched_event_count=snapshot["unmatched_event_count"])
        write_snapshot_atomic(output, snapshot)
    except HTTPError as exc:
        code = getattr(exc, "code", None)
        reason = "rate limited" if code == 429 else f"HTTP {code}"
        print(f"FPL Data odds fetch: Odds API {reason}; snapshot not written.", file=stdout)
        return dict(status="not_used", wrote=False, matched_fixture_count=0, reason=reason)
    except (URLError, TimeoutError, ConnectionResetError, OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"FPL Data odds fetch: {type(exc).__name__}: {exc}; snapshot not written.", file=stdout)
        return dict(status="not_used", wrote=False, matched_fixture_count=0, reason=str(exc))
    print(
        f"FPL Data odds fetch: wrote {snapshot['matched_fixture_count']} matched fixtures "
        f"from {PROVIDER} at {snapshot['observed_at']}.",
        file=stdout,
    )
    return dict(status="ok", wrote=True, matched_fixture_count=snapshot["matched_fixture_count"],
                provider=PROVIDER, observed_at=snapshot["observed_at"], output=str(output))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=Path("exports/market_odds/validated_snapshot.json"))
    args = parser.parse_args(argv)
    run_fetch(output=args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
