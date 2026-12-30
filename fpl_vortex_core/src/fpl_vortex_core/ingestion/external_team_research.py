"""Optional, local-only research sources. Never substitutes for FPL or VORTEX."""
import argparse
import csv
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import io
import json
import math
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, HTTPRedirectHandler, build_opener

from ..benchmark.fdr_cycle import _write_once, canonical
from .point_in_time import instant

OUTCOMES_URL = "https://football-data.co.uk/mmz4281/2526/E0.csv"
UNDERSTAT_PUBLIC = "https://understat.com/getLeagueData/EPL/"
APIFY_URL = "https://api.apify.com/v2/actors/serenido~football-xg-scraper/run-sync-get-dataset-items"
APIFY_INPUT = {"mode": "table", "leagues": ["EPL"], "seasons": ["current"]}
OUTCOMES_FIELDS = {"Div", "Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "FTR"}
MAX_BYTES = 2_000_000


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _read(request, *, timeout, allowed_urls):
    try:
        with build_opener(_NoRedirect()).open(request, timeout=timeout) as response:
            if response.geturl() not in allowed_urls:
                raise ValueError("Unexpected provider URL")
            data = response.read(MAX_BYTES + 1)
            count = response.headers.get("X-Apify-Pagination-Total")
    except HTTPError as exc:
        raise ValueError(f"Research provider returned HTTP {exc.code}") from None
    except (URLError, TimeoutError) as exc:
        raise ValueError("Research provider did not return data; do not retry an Actor automatically") from None
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError("Missing or oversized research response")
    return data, count


def _name(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 100:
        raise ValueError("Invalid team identity")
    return " ".join(value.split())


def _integer(value, lo, hi):
    if type(value) is str and re.fullmatch(r"-?[0-9]+", value):
        value = int(value)
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError("Invalid research match or table count")
    return value


def _metric(value, hi):
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= hi:
        raise ValueError("Missing or invalid team metric")
    return float(value)


def _season(season):
    match = re.fullmatch(r"(20[0-9]{2})-(\d{2})", season) if isinstance(season, str) else None
    if not match or (int(match[1]) + 1) % 100 != int(match[2]):
        raise ValueError("Expected a season like 2026-27")
    return match[1]


def normalize_outcomes_2526(raw):
    """2025/26 settled results only; ignore odds and never use as pre-match facts."""
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    fields = reader.fieldnames or []
    if not OUTCOMES_FIELDS <= set(fields) or len(fields) != len(set(fields)):
        raise ValueError("Football-Data result schema changed")
    rows, fixtures, teams = [], set(), set()
    for rec in reader:
        if not any(rec.values()):
            continue
        if None in rec or rec["Div"] != "E0":
            raise ValueError("Malformed row or wrong league")
        date = datetime.strptime(rec["Date"], "%d/%m/%Y").date()
        if not datetime(2025, 7, 1).date() <= date < datetime(2026, 7, 1).date():
            raise ValueError("Result belongs to a different season")
        home, away = _name(rec["HomeTeam"]), _name(rec["AwayTeam"])
        home_goals, away_goals = _integer(rec["FTHG"], 0, 30), _integer(rec["FTAG"], 0, 30)
        result = "H" if home_goals > away_goals else "A" if home_goals < away_goals else "D"
        if home == away or (home, away) in fixtures or rec["FTR"] != result:
            raise ValueError("Invalid, duplicate or inconsistent settled result")
        fixtures.add((home, away))
        teams.update((home, away))
        stats = {name: _integer(rec[key].strip(), 0, 200) if rec.get(key, "").strip() else None
                 for name,key in (("home_shots","HS"),("away_shots","AS"),
                     ("home_shots_on_target","HST"),("away_shots_on_target","AST"),
                     ("home_corners","HC"),("away_corners","AC"),("home_yellows","HY"),
                     ("away_yellows","AY"),("home_reds","HR"),("away_reds","AR"))}
        for side in ("home", "away"):
            a, b = stats[side+"_shots"], stats[side+"_shots_on_target"]
            if a is not None and b is not None and b > a:
                raise ValueError("Shots on target exceed total shots")
        def odds(keys):
            numbers = [float(rec[key]) if rec.get(key, "").strip() else None for key in keys]
            if any(x is not None and (not math.isfinite(x) or x <= 1.) for x in numbers):
                raise ValueError("Invalid archive market observation")
            return dict(zip(("home", "draw", "away"), numbers))
        rows.append(dict(date=date.isoformat(), home_team=home, away_team=away,
                         home_goals=home_goals, away_goals=away_goals, result=result,
                         match_stats=stats,
                         archived_market_average={"pre_closing": odds(("AvgH","AvgD","AvgA")),
                                                  "closing": odds(("AvgCH","AvgCD","AvgCA")),
                                                  "observation_time_verified": False}))
    if len(rows) != 380 or len(teams) != 20 or fixtures != {(h, a) for h in teams for a in teams if h != a}:
        raise ValueError("Incomplete 2025/26 Premier League fixture ledger")
    return sorted(rows, key=lambda row: (row["date"], row["home_team"], row["away_team"]))


def recent_result_form(ledger, team, *, before_date, matches=5):
    """Compute form only from strictly earlier dates in the Football-Data ledger."""
    cutoff = datetime.strptime(before_date, "%Y-%m-%d").date()
    if type(matches) is not int or not 1 <= matches <= 38:
        raise ValueError("Form window must be 1–38 matches")
    team = _name(team)
    if team not in {r[k] for r in ledger for k in ("home_team", "away_team")}:
        raise ValueError("Unknown Football-Data team; map an exact provider identity first")
    eligible = [r for r in ledger if team in (r["home_team"],r["away_team"])
                and datetime.strptime(r["date"], "%Y-%m-%d").date() < cutoff]
    scored = sorted(eligible,key=lambda r:r["date"])[-matches:]
    goals = [(r["home_goals"],r["away_goals"]) if r["home_team"]==team else
             (r["away_goals"],r["home_goals"]) for r in scored]
    return dict(team=team,matches=len(goals),goals_for=sum(a for a,_ in goals),
                goals_against=sum(b for _,b in goals),
                points=sum(3 if a>b else 1 if a==b else 0 for a,b in goals))

def normalize_apify_table(raw, *, expected_season):
    year = _season(expected_season)
    rows = json.loads(raw)
    if not isinstance(rows, list) or len(rows) != 20:
        raise ValueError("Expected a complete 20-team EPL table")
    seen, out = set(), []
    for row in rows:
        if (not isinstance(row, dict) or row.get("league") not in ("EPL", "Premier League (England)", "Premier League")
                or str(row.get("season")) not in (expected_season, expected_season.replace("-", "/"), year)):
            raise ValueError("Mixed or unexpected Apify league or season")
        club = _name(row["team"])
        k = club.casefold()
        if k in seen:
            raise ValueError("Duplicate Apify team")
        seen.add(k)
        played = _integer(row["played"], 0, 38)
        out.append(dict(team=club, played=played, points=_integer(row["points"], -30, 3*played),
                        understat_team_xg=_metric(row["xG"], 600),
                        understat_team_xga=_metric(row["xGA"], 600),
                        understat_team_npxg=_metric(row["npxG"], 600) if row.get("npxG") is not None else None,
                        understat_team_ppda=_metric(row["ppda"], 10000) if row.get("ppda") is not None else None,
                        understat_team_expected_points=_metric(row["xPts"], 3*played + .02)))
    return sorted(out, key=lambda row: row["team"])


def _bundle(url, raw, rows, output, *, source, season, observed_at):
    observed = instant(observed_at)
    if observed > datetime.now(timezone.utc):
        raise ValueError("Research observation time is in the future")
    header = dict(source=source, source_url=url, retrieved_at=observed.isoformat(),
                  source_sha256=sha256(raw).hexdigest(), season=season, league="EPL",
                  scope="supplementary_research_only", feature_pre_deadline_verified=False,
                  production_release_enabled=False, model_promotion_allowed=False)
    data = canonical(dict(metadata=header, rows=rows))
    uid = sha256(data).hexdigest()
    location = Path(output) / uid
    _write_once(location / "research.json", data)
    receipt = dict(**header, research_sha256=uid, rows=len(rows))
    _write_once(location / "receipt.json", canonical(receipt) + b"\n")
    return receipt


def collect_outcomes(output):
    raw, _ = _read(Request(OUTCOMES_URL, headers={"User-Agent": "FPL research"}),
                   timeout=20, allowed_urls={OUTCOMES_URL})
    return _bundle(OUTCOMES_URL, raw, normalize_outcomes_2526(raw), output, source="football_data_settled_outcomes",
                   season="2025-26", observed_at=datetime.now(timezone.utc).isoformat())


def import_apify(output, payload, *, expected_season, observed_at):
    """Validate an existing manual Actor export without network or Apify credits."""
    with Path(payload).open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("Missing or oversized Apify export")
    return _bundle(APIFY_URL, raw, normalize_apify_table(raw, expected_season=expected_season), output,
                   source="understat_apify_team_xpts", season=expected_season, observed_at=observed_at)


def run_apify(output, *, expected_season, max_charge_usd):
    """Explicit manual run only. Budget cap and key required; never auto-retry."""
    _season(expected_season)
    try:
        cap = Decimal(str(max_charge_usd))
    except InvalidOperation:
        raise ValueError("Set an explicit positive Apify charge cap") from None
    if not cap.is_finite() or not Decimal("0.01") <= cap <= 1:
        raise ValueError("Set an explicit Apify charge cap from USD 0.01 to 1; default runs never call Apify")
    token = os.environ.get("APIFY_TOKEN")
    if not token or not re.fullmatch(r"[A-Za-z0-9_.~-]+", token):
        raise ValueError("Use a valid APIFY_TOKEN environment variable")
    # A network failure can leave an Actor running. There is no automatic retry.
    url = APIFY_URL + "?" + urlencode({"maxTotalChargeUsd": str(cap), "maxItems": 20,
                                      "timeout": 90, "restartOnError": "false",
                                      "forcePermissionLevel": "LIMITED_PERMISSIONS", "format": "json"})
    req = Request(url, data=canonical(APIFY_INPUT), method="POST",
                  headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    raw, total = _read(req, timeout=120, allowed_urls={url})
    if total is not None:
        _integer(total, 20, 20)
    return _bundle(APIFY_URL, raw, normalize_apify_table(raw, expected_season=expected_season), output,
                   source="understat_apify_team_xpts", season=expected_season,
                   observed_at=datetime.now(timezone.utc).isoformat())


def normalize_understat_fixtures(raw, *, expected_season):
    """Public fixture xG only; no extraction from error pages or future fixtures."""
    year = int(_season(expected_season))
    try:
        payload = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ValueError("Understat did not return fixture JSON (maintenance or endpoint unavailable)") from None
    if not isinstance(payload, dict) or not isinstance(payload.get("dates"), list):
        raise ValueError("Understat fixture response shape changed")
    rows, seen, fixture_keys = [], set(), set()
    for r in payload["dates"]:
        if not isinstance(r, dict) or type(r.get("isResult")) is not bool:
            raise ValueError("Understat fixture status is missing")
        if not r["isResult"]:
            continue
        mid = _integer(r["id"], 1, 10**10)
        stamp = datetime.strptime(r["datetime"], "%Y-%m-%d %H:%M:%S")
        if not datetime(year, 7, 1) <= stamp < datetime(year + 1, 7, 1):
            raise ValueError("Understat result belongs to a different season")
        home, away = _name(r["h"]["title"]), _name(r["a"]["title"])
        if mid in seen or home == away or (home, away) in fixture_keys:
            raise ValueError("Duplicate or invalid Understat fixture")
        seen.add(mid)
        fixture_keys.add((home, away))
        def xg(side):
            value = r["xG"][side]
            if isinstance(value, str) and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value):
                value = float(value)
            return _metric(value, 30)
        rows.append(dict(understat_fixture_id=mid, source_date=stamp.date().isoformat(),
                         source_kickoff_text=r["datetime"], source_kickoff_timezone="not_asserted",
                         home_team=home, away_team=away, home_goals=_integer(r["goals"]["h"], 0, 30),
                         away_goals=_integer(r["goals"]["a"], 0, 30),
                         home_xg=xg("h"), away_xg=xg("a")))
    if not 0 < len(rows) <= 380:
        raise ValueError("No settled xG fixtures or unexpected fixture coverage")
    return sorted(rows, key=lambda row: (row["source_date"], row["understat_fixture_id"]))


def _numeric_string(value):
    if isinstance(value, str) and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value):
        return float(value)
    return value


def normalize_understat_players(raw):
    """League-season totals from the same public response, not gameweek forecasts."""
    obj = json.loads(raw)
    players = obj["players"]
    if not isinstance(players, list) or not 0 < len(players) <= 1500:
        raise ValueError("Missing or unexpected Understat players table")
    seen, rows = set(), []
    for p in players:
        pid = _integer(p["id"], 1, 10**10)
        if pid in seen:
            raise ValueError("Duplicate Understat player")
        seen.add(pid)
        mins = _integer(p["time"], 0, 4500)
        xg = _metric(_numeric_string(p["xG"]), 200)
        xa = _metric(_numeric_string(p["xA"]), 200)
        npxg = _metric(_numeric_string(p["npxG"]), 200)
        if npxg > xg + .001:
            raise ValueError("Non-penalty xG exceeds total player xG")
        rows.append(dict(understat_player_id=pid, player_name=_name(p["player_name"]),
                         provider_team_label=_name(p["team_title"]), appearances=_integer(p["games"], 0, 38),
                         minutes=mins, xg=xg, xa=xa, npxg=npxg,
                         xg_per90=90*xg/mins if mins else None, xa_per90=90*xa/mins if mins else None))
    return sorted(rows, key=lambda r:r["understat_player_id"])


def normalize_understat_shots(raw, *, match_id):
    """Accept a held Understat match JSON export. Never batch-scrape matches."""
    match_id = _integer(match_id, 1, 10**10)
    shots = json.loads(raw)["shots"]
    if not isinstance(shots, dict) or set(shots) != {"h","a"} or not all(isinstance(x,list) for x in shots.values()):
        raise ValueError("Invalid Understat shot sides")
    seen, rows = set(), []
    for side in ("h","a"):
        for s in shots[side]:
            sid = _integer(s["id"],1,10**10)
            if sid in seen or _integer(s["match_id"],1,10**10) != match_id:
                raise ValueError("Duplicate shot or wrong Understat match")
            seen.add(sid)
            rows.append(dict(understat_match_id=match_id,understat_shot_id=sid,side=side,
                             minute=_integer(s["minute"],0,150),
                             x_fraction=_metric(_numeric_string(s["X"]),1),
                             y_fraction=_metric(_numeric_string(s["Y"]),1),
                             xg=_metric(_numeric_string(s["xG"]),1),
                             situation=_name(s["situation"]),body_part=_name(s["shotType"]),
                             result=_name(s["result"])))
    if not 0 < len(rows) <= 150:
        raise ValueError("No shots or implausible match size")
    return sorted(rows,key=lambda s:(s["minute"],s["understat_shot_id"]))


def import_understat_shots(output, payload, *, expected_season, match_id, observed_at):
    _season(expected_season)
    match_id = _integer(match_id,1,10**10)
    with Path(payload).open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("Missing or oversized Understat shot export")
    return _bundle(f"https://understat.com/match/{match_id}", raw,
                   normalize_understat_shots(raw,match_id=match_id), output,
                   source="understat_manual_shots_season_declared_not_joined",
                   season=expected_season, observed_at=observed_at)

def collect_understat(output, *, expected_season):
    year = _season(expected_season)
    url = UNDERSTAT_PUBLIC + year
    raw, _ = _read(Request(url, headers={"User-Agent": "FPL Vortex research", "Accept": "application/json"}),
                   timeout=20, allowed_urls={url})
    return _understat_league_bundle(Path(output), raw, expected_season=expected_season,
                                   observed_at=datetime.now(timezone.utc).isoformat())


def import_understat_league(output, payload, *, expected_season, observed_at):
    with Path(payload).open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("Missing or oversized Understat league export")
    return _understat_league_bundle(Path(output),raw,expected_season=expected_season,observed_at=observed_at)


def _understat_league_bundle(output, raw, *, expected_season, observed_at):
    url = UNDERSTAT_PUBLIC + _season(expected_season)
    when = instant(observed_at)
    fixtures = normalize_understat_fixtures(raw, expected_season=expected_season)
    if any(r["source_date"] > when.date().isoformat() for r in fixtures):
        raise ValueError("Understat marked a future date as settled")
    receipt = _bundle(url, raw, fixtures, output / "fixtures",
                      source="understat_observed_fixture_xg", season=expected_season, observed_at=when.isoformat())
    try:
        players = normalize_understat_players(raw)
    except (KeyError, TypeError, ValueError):
        receipt["player_season_totals"] = {"status":"unavailable"}
    else:
        receipt["player_season_totals"] = _bundle(url, raw, players, output / "players",
             source="understat_observed_player_season_totals", season=expected_season, observed_at=when.isoformat())
    return receipt


def refresh_sources(output, *, xg_season):
    """Independent free fetches. No paid fallback and no production activation."""
    _season(xg_season)
    out = Path(output)
    suppliers = {"football_data": lambda: collect_outcomes(out / "football-data"),
                 "understat": lambda: collect_understat(out / "understat", expected_season=xg_season)}
    results = {}
    for provider, collect in suppliers.items():
        try:
            results[provider] = dict(status="verified", receipt=collect())
        except ValueError as exc:
            results[provider] = dict(status="unavailable", reason=str(exc))
        except (KeyError, TypeError, AttributeError):
            results[provider] = dict(status="unavailable", reason="Provider schema did not match expected fields")
    result = dict(status="complete" if all(v["status"] == "verified" for v in results.values()) else "incomplete",
                  sources=results, paid_actor_called=False, production_release_enabled=False,
                  checked_at=datetime.now(timezone.utc).isoformat())
    raw = canonical(result)
    _write_once(out / "checks" / sha256(raw).hexdigest() / "receipt.json", raw + b"\n")
    return result


def import_bigballs_statistics(output, payload, *, match_id, expected_season, observed_at, rights_verified):
    """Read only an already-authorized file; never call a keyed BigBallsData endpoint."""
    from .bigballs_research import parse_free_statistics

    _season(expected_season)
    if not isinstance(match_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", match_id):
        raise ValueError("Invalid BigBallsData match ID")
    if rights_verified is not True:
        raise ValueError("Verify your rights to use this BigBallsData export")
    with Path(payload).open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("Missing or oversized BigBallsData export")
    rows = parse_free_statistics(json.loads(raw),match_id=match_id,
                                 observed_at=instant(observed_at),rights_verified=rights_verified)
    return _bundle("https://bigballsdata.com/openapi.json",raw,rows,output,
                   source="bigballsdata_free_team_counts_season_declared_not_joined",
                   season=expected_season,observed_at=observed_at)

def import_pitch_shots(output, payload, *, source_url, expected_season, observed_at):
    """Import a captured PitchAPI shot response without sending a request."""
    from .pitch_api_research import parse_match_shots, parse_shot

    _season(expected_season)
    with Path(payload).open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("Missing or oversized PitchAPI export")
    if source_url.endswith("/shots"):
        rows = parse_match_shots(raw, source_url)
    else:
        rows = [parse_shot(raw, source_url)]
    return _bundle(source_url, raw, rows, output, source="pitchapi_shots_season_declared_not_joined",
                   season=expected_season, observed_at=observed_at)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="action", required=True)
    commands.add_parser("football-data").add_argument("--output", type=Path, required=True)
    refresh = commands.add_parser("refresh", help="Free independent Football-Data and Understat fetches")
    refresh.add_argument("--season", required=True)
    refresh.add_argument("--output", type=Path, required=True)
    league = commands.add_parser("understat-league-import")
    league.add_argument("--season",required=True)
    league.add_argument("--payload",type=Path,required=True)
    league.add_argument("--observed-at",required=True)
    league.add_argument("--output",type=Path,required=True)
    shots = commands.add_parser("understat-shots-import")
    shots.add_argument("--season",required=True)
    shots.add_argument("--match-id",required=True)
    shots.add_argument("--payload",type=Path,required=True)
    shots.add_argument("--observed-at",required=True)
    shots.add_argument("--output",type=Path,required=True)
    big = commands.add_parser("bigballs-import")
    big.add_argument("--season",required=True)
    big.add_argument("--match-id",required=True)
    big.add_argument("--payload",type=Path,required=True)
    big.add_argument("--observed-at",required=True)
    big.add_argument("--output",type=Path,required=True)
    big.add_argument("--rights-verified",action="store_true")
    pitch = commands.add_parser("pitchapi-import")
    pitch.add_argument("--season",required=True)
    pitch.add_argument("--source-url",required=True)
    pitch.add_argument("--payload",type=Path,required=True)
    pitch.add_argument("--observed-at",required=True)
    pitch.add_argument("--output",type=Path,required=True)
    offline = commands.add_parser("apify-import")
    run = commands.add_parser("apify-run", help="Manual Actor execution that may incur charges")
    for sub in (offline, run):
        sub.add_argument("--output", type=Path, required=True)
        sub.add_argument("--season", required=True)
    offline.add_argument("--payload", type=Path, required=True)
    offline.add_argument("--observed-at", required=True)
    run.add_argument("--max-charge-usd", required=True)
    a = p.parse_args()
    if a.action == "football-data":
        receipt = collect_outcomes(a.output)
    elif a.action == "refresh":
        receipt = refresh_sources(a.output, xg_season=a.season)
    elif a.action == "understat-league-import":
        receipt = import_understat_league(a.output,a.payload,expected_season=a.season,
                                         observed_at=a.observed_at)
    elif a.action == "understat-shots-import":
        receipt = import_understat_shots(a.output,a.payload,expected_season=a.season,
                                        match_id=a.match_id,observed_at=a.observed_at)
    elif a.action == "pitchapi-import":
        receipt = import_pitch_shots(a.output,a.payload,source_url=a.source_url,
                                    expected_season=a.season,observed_at=a.observed_at)
    elif a.action == "bigballs-import":
        receipt = import_bigballs_statistics(a.output,a.payload,match_id=a.match_id,
                  expected_season=a.season,observed_at=a.observed_at,rights_verified=a.rights_verified)
    elif a.action == "apify-import":
        receipt = import_apify(a.output, a.payload, expected_season=a.season, observed_at=a.observed_at)
    else:
        receipt = run_apify(a.output, expected_season=a.season, max_charge_usd=a.max_charge_usd)
    print(json.dumps(receipt, indent=2))
    if receipt.get("status") == "incomplete":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
