"""Adapt canonical match observations to the locally copied FDR market math.

The original comparison remains unchanged. Only data-shape adaptation and output
provenance are added here. Free historical closing prices are not live quotes.
"""
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from urllib.request import Request, urlopen
from math import fsum, isfinite

from .config import load
from .market_comparison import compare
from .temporal import Snapshots

SOURCE_COMMIT = "19d777d3d40d146593a897d8d68b8fe2c8436d37"

def _vx_norm_team_name(value):
    text = str(value or "").strip().lower()
    for a, b in (("&", "and"), ("-", " "), ("_", " "), (".", ""), ("'", "")):
        text = text.replace(a, b)
    text = " ".join(text.split())
    aliases = {
        "man city": "manchester city",
        "man utd": "manchester united",
        "man united": "manchester united",
        "spurs": "tottenham hotspur",
        "tottenham": "tottenham hotspur",
        "wolves": "wolverhampton wanderers",
        "wolverhampton": "wolverhampton wanderers",
        "west ham": "west ham united",
        "brighton": "brighton and hove albion",
        "newcastle": "newcastle united",
        "nottingham forest": "nottingham forest",
        "nottm forest": "nottingham forest",
        "leeds": "leeds united",
    }
    return aliases.get(text, text)

TEAM_ALIASES = {
    "afc bournemouth": "bournemouth",
    "brighton hove albion": "brighton and hove albion",
    "sunderland afc": "sunderland",
    "ipswich": "ipswich town",
    "leicester": "leicester city",
}

def normalise(value):
    name = _vx_norm_team_name(value)
    return _vx_norm_team_name(TEAM_ALIASES.get(name, name))


def download_closing(url):
    request = Request(url, headers={"User-Agent":"FPL-VORTEX-market-reference/1.0"})
    with urlopen(request, timeout=25) as response:
        raw = response.read(2_000_001)
    if not raw or len(raw) > 2_000_000:
        raise ValueError("Closing odds download is empty or too large")
    return raw


def build(boot, fixtures, clubs, *, root=None, now=None, closing_load=None):
    """Compare the latest fully settled round; return explicit coverage and fixture rows."""
    now = now or datetime.now(timezone.utc)
    closing_load = closing_load or download_closing
    rows = [r for r in clubs["match_observations"]
            if r["provider_confirmed"] and r["settlement"] == "settled"]
    observations = [dict(home=r["home_team_id"], away=r["away_team_id"],
                         kickoff=r["kickoff_utc"], home_goals=r["home_goals"],
                         away_goals=r["away_goals"], home_xg=r["home_xg"],
                         away_xg=r["away_xg"]) for r in rows]
    evidence = {"closing_sha256": None, "closing_status": "not_requested"}

    def closing(url):
        try:
            raw = closing_load(url)
            if not raw or len(raw) > 2_000_000:
                raise ValueError("Invalid closing odds payload")
        except (OSError, RuntimeError, ValueError):
            evidence["closing_status"] = "unavailable"
            raise
        evidence.update(closing_sha256=sha256(raw).hexdigest(), closing_status="received")
        return raw

    # This local optional directory admits only original receipt-backed odds.
    # No remote repository reads, credentials, or extra paid odds requests.
    archive = Path(root) / "historical_data" / "market_odds" if root is not None else None
    snapshots = Snapshots(archive) if archive is not None and (archive/"observations").is_dir() else None
    result = compare(boot["teams"], boot["events"], fixtures, observations,
                     snapshots, now, load(), normalise, closing=closing)
    actual = {r["fixture_id"]:r for r in rows}
    by_team = {t["id"]:[] for t in boot["teams"]}
    matches = []
    for match in result.get("matches", []):
        r = actual[match["fixture_id"]]
        h,a = r["home_xg"],r["away_xg"]
        mh,ma = h-match["home_delta"],a-match["away_delta"]
        if not all(isfinite(x) and x >= 0 for x in (mh,ma)):
            raise ValueError("Invalid recovered market goal rate")
        item = dict(match, gameweek=r["gameweek"], kickoff_utc=r["kickoff_utc"],
                    actual_home_xg=h,actual_away_xg=a,market_home_xg=mh,market_away_xg=ma,
                    home_defence_delta=ma-a,away_defence_delta=mh-h)
        matches.append(item)
        for team,xg,xgc,market_xg,market_xgc in ((match["home"],h,a,mh,ma),
                                                 (match["away"],a,h,ma,mh)):
            by_team[team].append((xg,xgc,market_xg,market_xgc))
    teams = []
    for t in boot["teams"]:
        values=by_team[t["id"]]
        totals=[fsum(v[i] for v in values) for i in range(4)] if values else [None]*4
        xg,xgc,mxg,mxgc=totals
        teams.append(dict(team_id=t["id"],name=t["name"],matches=len(values),
                          observed_xg=xg,observed_xgc=xgc,market_xg=mxg,market_xgc=mxgc,
                          attack_vs_market=result["deltas"].get(str(t["id"])),
                          defence_vs_market=mxgc-xgc if values else None))
    return dict(result, matches=matches, teams=teams,
                metadata=dict(schema_version="fpl-market-comparison-v1",season=clubs["metadata"]["season"],
                              generated_at=now.isoformat(),source_commit=SOURCE_COMMIT,
                              source_status="complete" if result.get("source") else "unavailable",
                              odds_scope="historical pre-match closing consensus or original pre-deadline receipts",
                              units="gameweek totals; positive attack and defence deltas are favourable",
                              observed_provider=clubs["metadata"]["observed_xg"]["provider"],
                              observed_source_tree=clubs["metadata"]["observed_xg"]["source_tree"],
                              observed_source_file_hashes=clubs["metadata"]["observed_xg"]["source_files_sha256"],
                              local_archive_available=snapshots is not None, **evidence))
