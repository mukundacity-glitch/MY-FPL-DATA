"""Private rolling fixture forecasts to GW38 using existing FPL kernels."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import gzip
from hashlib import sha256
import json
from math import isclose, isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

from ..adapters.fdr_planner import plan
from ..adapters.original_website import OriginalWebsitePlayer, _COUNT_FIELDS, _RATE_FIELDS
from ..benchmark.fdr_cycle import canonical
from ..ingestion.gameweek_clock import classify
from ..ingestion.official_team_feed import coherent_pair, coherent_schedule, capture, fetch, MAX_SOURCE_AGE
from ..ingestion.point_in_time import instant
from .player_statistics import _atomic

PLAYER_FIELDS = set(_COUNT_FIELDS) | set(_RATE_FIELDS) | {
    "id", "element_type", "team", "status", "chance_of_playing_next_round",
    "own_goals", "penalties_saved", "penalties_missed", "ep_next"}
TEAM_FIELDS = {"id", "short_name", "strength", "strength_overall_home", "strength_overall_away",
               "strength_attack_home", "strength_attack_away", "strength_defence_home", "strength_defence_away"}
GRID = ("xg", "xa", "xpts", "expected_minutes")


def digest(raw):
    return sha256(raw).hexdigest()


def number(x, left, right):
    return type(x) in (float, int) and isfinite(x) and left <= x <= right


def schedule(boot, fixtures, observed):
    events, start = coherent_schedule(boot, fixtures, observed=observed)
    if start is None:
        raise ValueError("No upcoming official FPL deadline")
    clock = classify(events, start, fixtures, observed=observed)
    if any(row["status"] == "conflicting_finalization" for row in clock["rounds"]):
        raise ValueError("Official fixture and settlement conflict")
    eligible, pending, by_club = {}, [], defaultdict(set)
    for f in fixtures:
        gw, at = f["event"], f["kickoff_time"]
        if gw is not None and gw < start:
            continue
        if (f["started"] is not False or f["finished"] is not False or
                f["team_h_score"] is not None or f["team_a_score"] is not None):
            raise ValueError("Started or scored fixture in forecast range")
        if gw is None or at is None:
            pending.append({k: f[k] for k in ("id", "event", "team_h", "team_a", "kickoff_time")})
            continue
        if instant(at) < instant(events[gw]["deadline_time"]):
            raise ValueError("Kickoff precedes official gameweek deadline")
        eligible[f["id"]] = f
        for club in f["team_h"], f["team_a"]:
            by_club[(club, gw)].add(f["id"])
    signature = {
        "season": clock["season"], "start_gameweek": start,
        "deadlines": {gw: events[gw]["deadline_time"] for gw in range(start, 39)},
        "fixtures": [{k: f[k] for k in ("id", "event", "team_h", "team_a", "kickoff_time",
                                       "team_h_difficulty", "team_a_difficulty")}
                     for f in sorted(eligible.values(), key=lambda row: row["id"])],
        "pending": sorted(pending, key=lambda row: row["id"]),
    }
    return clock, signature, eligible, by_club


def validate_players(rows, clubs, start, by_club, pending):
    seen = set()
    for p in rows:
        pid, gw = p["player_id"], p["gameweek"]
        if (type(pid) is not int or pid not in clubs or type(gw) is not int
                or not start <= gw <= 38 or (gw, pid) in seen):
            raise ValueError("Duplicate or invalid player-gameweek forecast")
        seen.add((gw, pid))
        club = clubs[pid]
        p["team_id"] = club
        expected = by_club[(club, gw)]
        ids = [q["fixture_id"] for q in p["fixtures"]]
        if (len(ids) != len(expected) or set(ids) != expected or p["fixture_count"] != len(ids)):
            raise ValueError("Player forecast does not reconcile to the fixture schedule")
        for q in p["fixtures"]:
            if not all(number(q[k], -100 if k == "xpts" else 0,
                              90 if k == "expected_minutes" else 100) for k in GRID):
                raise ValueError("Invalid fixture forecast estimate")
        sums = {k: sum(q[k] for q in p["fixtures"]) for k in GRID}
        if (not number(p["xpts"], -100*max(1,len(ids)), 100*max(1,len(ids)))
                or not isclose(p["xpts"], sums["xpts"], abs_tol=.005000001, rel_tol=0)
                or not number(p["expected_minutes"], 0, 90*len(ids))
                or not isclose(p["expected_minutes"], sums["expected_minutes"], abs_tol=1e-9)):
            raise ValueError("Player gameweek numbers differ from fixture sum")
        p["xg"], p["xa"] = sums["xg"], sums["xa"]
        waiting = [s["id"] for s in pending if s["event"] in (None, gw)
                   and club in (s["team_h"], s["team_a"])]
        p["unresolved_fixture_ids"] = waiting
        p["coverage"] = "partial" if waiting and ids else "pending" if waiting else "complete" if ids else "blank"
        if waiting and not ids:
            for key in GRID:
                p[key] = None
    if len(seen) != len(clubs)*(39-start):
        raise ValueError("Player season coverage incomplete")


def validate_teams(rows, fixtures):
    sides = defaultdict(dict)
    for row in rows:
        fid, venue = row["fixture_id"], row["venue"]
        if fid not in fixtures or venue not in ("H","A") or venue in sides[fid]:
            raise ValueError("Duplicate or invalid team fixture forecast")
        f = fixtures[fid]
        home = venue == "H"
        if (row["team_id"] != f["team_h" if home else "team_a"]
                or row["opponent_id"] != f["team_a" if home else "team_h"]
                or row["gameweek"] != f["event"]):
            raise ValueError("Team fixture orientation mismatch")
        odds = [row[k] for k in ("win_probability","draw_probability","loss_probability")]
        if (not all(number(x,0,1) for x in odds) or not isclose(sum(odds),1,abs_tol=1e-8)
                or not number(row["cs_probability"],0,1)
                or any(not number(row[k],0,20) for k in ("projected_goals","projected_goals_against"))):
            raise ValueError("Invalid team forecast probability or goal rate")
        sides[fid][venue] = row
    if set(sides) != set(fixtures) or any(set(s) != {"H","A"} for s in sides.values()):
        raise ValueError("Missing team fixture forecast")
    for pair in sides.values():
        for a,b in ((pair["H"],pair["A"]),(pair["A"],pair["H"])):
            if not (isclose(a["projected_goals"],b["projected_goals_against"],abs_tol=1e-8)
                    and isclose(a["win_probability"],b["loss_probability"],abs_tol=1e-8)):
                raise ValueError("Team forecasts disagree across fixture sides")


def build(root, *, load=fetch):
    bootstrap, schedule_source = coherent_pair(load)
    boot, fixtures = json.loads(bootstrap[0]), json.loads(schedule_source[0])
    cut = max(bootstrap[1], schedule_source[1])
    effective = min(bootstrap[2], schedule_source[2])
    clock, signature, known, by_club = schedule(boot, fixtures, cut)
    start = clock["next_gameweek"]
    deadline = instant(clock["next_deadline_utc"])
    player_fixtures = signature["fixtures"]
    payload = dict(target_gameweek=start, through_gameweek=38, target_deadline=deadline.isoformat(),
                   completed_events=len(clock["completed_gameweeks"]),
                   players=[{k:r[k] for k in PLAYER_FIELDS} for r in boot["elements"]],
                   teams=[{k:r[k] for k in TEAM_FIELDS} for r in boot["teams"]], fixtures=player_fixtures)
    evidence = dict(payload=payload, sha256=digest(json.dumps(payload,sort_keys=True,separators=(",",":"),
                                                             allow_nan=False).encode()),
                    evidence_class="point_in_time", observed_at=cut.isoformat(), effective_at=effective.isoformat())
    player_model = OriginalWebsitePlayer(root)
    players = player_model.predict(evidence)
    clubs = {p["id"]:p["team"] for p in boot["elements"]}
    validate_players(players, clubs, start, by_club, signature["pending"])
    team_model, team_rows = None, []
    if known:
        captures = {"bootstrap-static/": bootstrap, "fixtures/": schedule_source}
        archive, _ = capture(load=captures.__getitem__)
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"official.json.gz"
            path.write_bytes(archive)
            teams = plan(Path(root), path, expected_sha256=digest(archive), through_gameweek=38)
        team_model, team_rows = teams["model_id"], teams["predictions"]
    validate_teams(team_rows, known)
    made = datetime.now(timezone.utc)
    if not cut <= made < deadline or made - effective > MAX_SOURCE_AGE:
        raise ValueError("Forecast capture aged out or crossed a deadline")
    return {
        "metadata": {"schema_version": 1, "production_release_enabled": False, "scope": "private_research",
                     "season": clock["season"], "start_gameweek": start, "last_gameweek": 38,
                     "settled_gameweeks": clock["completed_gameweeks"], "generated_at": made.isoformat(),
                     "observed_at": cut.isoformat(), "source_effective_at": effective.isoformat(),
                     "target_deadline": deadline.isoformat(), "schedule_sha256": digest(canonical(signature)),
                     "official_bootstrap_sha256": digest(bootstrap[0]), "official_fixtures_sha256": digest(schedule_source[0]),
                     "player_input_sha256": evidence["sha256"], "player_model": player_model.model_id,
                     "team_model": team_model, "player_count": len(clubs), "gameweek_player_rows": len(players),
                     "player_fixture_rows": sum(p["fixture_count"] for p in players),
                     "fixtures_forecast": len(known), "team_fixture_rows": len(team_rows),
                     "unresolved_fixtures": len(signature["pending"]),
                     "player_coverage": dict(Counter(p["coverage"] for p in players)),
                     "team_xa_available": False,
                     "team_probability_interpretation": "conditional_point_estimates_not_parameter_uncertainty",
                     "team_fdr_interpretation": "ordinal_display_bands_not_calibrated_forecast_metrics",
                     "market_odds_status": "not_used",
                     "assumptions": "Frozen current-roster scenario. Future lineups, transfers and health are unknown; xg and xa are model expected goals/assists using blended rates, not observed or shot-quality provider values. Team xPts means league points. Team and players use separate existing research kernels."},
        "schedule": signature, "team_fixture_forecasts": team_rows, "player_gameweek_forecasts": players,
    }


def verify(output):
    output = Path(output)
    receipt = json.loads((output/"receipt.json").read_bytes())
    compressed = (output/"latest.json.gz").read_bytes()
    raw = gzip.decompress(compressed)
    if digest(raw) != receipt["json_sha256"] or digest(compressed) != receipt["gzip_sha256"]:
        raise ValueError("Forecast export checksum mismatch")
    data = json.loads(raw)
    if (receipt != dict(data["metadata"], json_sha256=digest(raw), gzip_sha256=digest(compressed))
            or digest(canonical(data["schedule"])) != receipt["schedule_sha256"]):
        raise ValueError("Forecast export metadata mismatch")
    return receipt


def export(doc, output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    raw = canonical(doc)
    compressed = gzip.compress(raw, mtime=0)
    if gzip.decompress(compressed) != raw:
        raise ValueError("Forecast compression failed")
    receipt = dict(doc["metadata"], json_sha256=digest(raw), gzip_sha256=digest(compressed))
    _atomic(output/"latest.json.gz", compressed)
    _atomic(output/"receipt.json", canonical(receipt))
    return verify(output)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."))
    cli.add_argument("--output", type=Path)
    cli.add_argument("--verify-only", action="store_true")
    cli.add_argument("--schedule-only", action="store_true")
    args = cli.parse_args()
    if args.schedule_only:
        boot, fixture = coherent_pair(fetch)
        clock, state, known, _ = schedule(json.loads(boot[0]), json.loads(fixture[0]), max(boot[1],fixture[1]))
        print(json.dumps(dict(schedule_sha256=digest(canonical(state)), season=clock["season"],
                              start_gameweek=clock["next_gameweek"], settled_gameweeks=clock["completed_gameweeks"],
                              confirmed_fixtures=len(known), unresolved_fixtures=len(state["pending"])), indent=2))
    else:
        if args.output is None:
            cli.error("--output is required for a forecast or verification")
        print(json.dumps(verify(args.output) if args.verify_only else export(build(args.root), args.output), indent=2))


if __name__ == "__main__":
    main()
