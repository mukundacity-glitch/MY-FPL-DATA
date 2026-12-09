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
        rows.append(dict(date=date.isoformat(), home_team=home, away_team=away,
                         home_goals=home_goals, away_goals=away_goals, result=result))
    if len(rows) != 380 or len(teams) != 20 or fixtures != {(h, a) for h in teams for a in teams if h != a}:
        raise ValueError("Incomplete 2025/26 Premier League fixture ledger")
    return sorted(rows, key=lambda row: (row["date"], row["home_team"], row["away_team"]))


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


def collect_understat(output, *, expected_season):
    year = _season(expected_season)
    url = UNDERSTAT_PUBLIC + year
    raw, _ = _read(Request(url, headers={"User-Agent": "FPL Vortex research", "Accept": "application/json"}),
                   timeout=20, allowed_urls={url})
    return _bundle(url, raw, normalize_understat_fixtures(raw, expected_season=expected_season), output,
                   source="understat_observed_fixture_xg", season=expected_season,
                   observed_at=datetime.now(timezone.utc).isoformat())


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


def main():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="action", required=True)
    commands.add_parser("football-data").add_argument("--output", type=Path, required=True)
    refresh = commands.add_parser("refresh", help="Free independent Football-Data and Understat fetches")
    refresh.add_argument("--season", required=True)
    refresh.add_argument("--output", type=Path, required=True)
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
    elif a.action == "apify-import":
        receipt = import_apify(a.output, a.payload, expected_season=a.season, observed_at=a.observed_at)
    else:
        receipt = run_apify(a.output, expected_season=a.season, max_charge_usd=a.max_charge_usd)
    print(json.dumps(receipt, indent=2))
    if receipt.get("status") == "incomplete":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
