"""Independent live FPL verification of a frozen Master Engine research edition.

A match proves current schedule and roster agreement, not a newly calculated
forecast, a performance guarantee, or permission to publish.
"""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import gzip
import json
from pathlib import Path

from .official_team_feed import coherent_pair, coherent_schedule, fetch
from .point_in_time import instant
from ..benchmark.fdr_cycle import canonical, _write_once
from ..master import read, PROFILE

ROSTER_FIELDS = ("code", "team", "element_type", "now_cost", "status", "chance_of_playing_next_round")


def _index(rows):
    out = {}
    for row in rows:
        pid = row["id"]
        if type(pid) is not int or pid < 1 or pid in out:
            raise ValueError("Invalid/duplicate official records")
        out[pid] = row
    return out


def assess(edition, roster, live_bootstrap, live_fixtures, *, observed, max_hours=24):
    """Use same-typed fields from separate captures; don't inject new info into an old edition."""
    if type(max_hours) is not int or not 1 <= max_hours <= 24:
        raise ValueError("Maximum forecast age must be 1–24 hours")
    clock = instant(observed)
    info = edition["metadata"]
    if (info["selected_math"] != PROFILE or info["production_release_enabled"] is not False
            or info["model_promotion_allowed"] is not False):
        raise ValueError("Unsupported Master Engine selection")
    verdicts = []
    table = edition["tables"]
    generation, frozen, period_end = map(instant,(info["fixture_generated_at"],
            info["original_forecast_frozen_at"],info["target_deadline"]))
    if not generation <= frozen <= clock < period_end:
        verdicts.append("forecast_is_future_dated_or_target_deadline_passed")
    if clock - generation > timedelta(hours=max_hours):
        verdicts.append("forecast_too_old")
    current, target = coherent_schedule(live_bootstrap,live_fixtures,observed=clock)
    year = instant(current[1]["deadline_time"]).year
    if f"{year}-{(year+1)%100:02}" != info["season"]:
        verdicts.append("season_changed")
    if target != info["gameweek"] or target is None or instant(current[target]["deadline_time"]) != period_end:
        verdicts.append("target_or_deadline_changed")
    expected, actual = {}, _index(live_fixtures)
    for row in table["team_fixture"]:
        fid = row["fixture_id"]
        old = expected.setdefault(fid,dict(event=row["gameweek"],kickoff=instant(row["kickoff_utc"])))
        if old["event"]!=row["gameweek"] or old["kickoff"]!=instant(row["kickoff_utc"]):
            raise ValueError("Master Engine fixture sides conflict")
        side = row["venue"]
        if side not in ("H","A") or side in old:
            raise ValueError("Master Engine fixture side is invalid/duplicate")
        old[side] = row["team_id"]
    fixture_drifts = 0
    for fid,r in expected.items():
        fx = actual.get(fid)
        if (fx is None or fx.get("kickoff_time") is None or r.get("H") != fx["team_h"]
                or r.get("A") != fx["team_a"] or r["event"] != fx["event"]
                or r["kickoff"] != instant(fx["kickoff_time"]) or fx.get("started") is True
                or fx.get("finished_provisional") is True or fx["finished"] is not False
                or fx["team_h_score"] is not None or fx["team_a_score"] is not None):
            fixture_drifts += 1
    known_now = {fid for fid,f in actual.items() if f["event"] is not None and
                info["gameweek"] <= f["event"] <= 38 and f["kickoff_time"] is not None}
    missing = len(known_now - set(expected))
    if fixture_drifts or missing:
        verdicts.append("forecast_fixture_plan_changed")
    old_players,new_players = _index(roster["bootstrap"]["elements"]),_index(live_bootstrap["elements"])
    ids = {r["player_id"] for r in table["player_gameweek"]}
    if not ids or not ids <= old_players.keys():
        raise ValueError("Master Engine is not covered by its pinned official roster")
    changes = {k:0 for k in ROSTER_FIELDS}
    for pid in ids & new_players.keys():
        for k in ROSTER_FIELDS:
            if k not in old_players[pid] or k not in new_players[pid]:
                raise ValueError(f"Missing required official player field: {k}")
            a,b = old_players[pid][k],new_players[pid][k]
            if type(a) is not type(b) or a != b:
                changes[k] += 1
    missing_players = len(ids - new_players.keys())
    unmodeled = len(new_players.keys() - ids)
    if missing_players or unmodeled or any(changes.values()):
        verdicts.append("official_player_information_changed")
    return dict(status="blocked" if verdicts else "verified_schedule_and_roster_fields",
          reason_codes=verdicts, schema_version="vortex-live-reference-1", season=info["season"],gameweek=info["gameweek"],
          checked_at=clock.isoformat(), model_generated_at=generation.isoformat(), target_deadline=period_end.isoformat(),
          fixtures_checked=len(expected), fixture_changes=fixture_drifts, unmodeled_scheduled_fixtures=missing,
          players_checked=len(ids), players_missing=missing_players, players_unmodeled=unmodeled, changed_roster_fields=changes,
          forecast_recomputed=False, production_release_enabled=False)


def run(bundle, *, expected_edition_sha256, roster, load=fetch, max_hours=24, destination=None):
    edition = read(bundle, expected_sha256=expected_edition_sha256)
    data = Path(roster).read_bytes()
    historical_sha = sha256(data).hexdigest()
    if historical_sha != edition["metadata"]["source_sha256"]["official_schedule"]:
        raise ValueError("Historical roster does not match the prediction bundle")
    b,f = coherent_pair(load)
    now = datetime.now(timezone.utc).isoformat()
    verdict = assess(edition,json.loads(gzip.decompress(data)),json.loads(b[0]),json.loads(f[0]),observed=now,max_hours=max_hours)
    report = dict(**verdict, edition_sha256=expected_edition_sha256,historical_roster_sha256=historical_sha,
        sources={k:dict(sha256=sha256(v[0]).hexdigest(),observed_at=v[1].isoformat(),effective_at=v[2].isoformat())
                 for k,v in (("bootstrap-static",b),("fixtures",f))})
    if destination is not None:
        _write_once(Path(destination),canonical(report)+b"\n")
    return report


if __name__=="__main__":
    import argparse
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--bundle",required=True)
    cli.add_argument("--sha256",required=True)
    cli.add_argument("--roster",required=True)
    cli.add_argument("--out",type=Path)
    args=cli.parse_args()
    r=run(args.bundle,expected_edition_sha256=args.sha256,roster=args.roster,destination=args.out)
    print(json.dumps(r,indent=2,allow_nan=False))
    raise SystemExit(0 if r["status"]=="verified_schedule_and_roster_fields" else 2)
