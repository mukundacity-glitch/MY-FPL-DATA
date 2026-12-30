"""Run the original portable V5 player kernel on an explicit research snapshot.

No network, V3 substitution, model promotion, manager state, or publication.
A supplied observation timestamp is not proof of historical availability.
"""
import argparse
from collections import defaultdict
from datetime import timedelta
from hashlib import sha256
import json
from pathlib import Path

from . import _portable_v5_math as model
from . import _portable_v5_fdr as fdr
from ..ingestion.official_team_feed import coherent_schedule

MODEL_ID = model.XPTS_MODEL
MODEL_BLOB = "b7b1f2eb62a46018d6900cd7157759f0654bbdfa"
FDR_BLOB = "2b3124e27654aeeee20408e037c23462513239ef"


def canonical(doc):
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _index(rows, label):
    out = {}
    for row in rows:
        key = row["id"]
        if type(key) is not int or key <= 0 or key in out:
            raise ValueError("Invalid or duplicate " + label)
        out[key] = row
    return out


def run_snapshot(snapshot, *, model_id, horizon=10):
    """Execute website default-pool V5, not its optional manual/detailed modes."""
    if model_id != MODEL_ID:
        raise ValueError("Requested model unavailable in V5 research runner")
    if type(horizon) is not int or not 1 <= horizon <= 10:
        raise ValueError("Horizon must be 1 to 10")
    snapshot_hash = sha256(canonical(snapshot)).hexdigest()
    boot, fixtures, payload = (snapshot[k] for k in ("bootstrap", "fixtures", "fdr"))
    observed = fdr.instant(snapshot["official_observed_at"])
    as_of = fdr.instant(snapshot["as_of"])
    if not timedelta(0) <= as_of - observed <= timedelta(minutes=30):
        raise ValueError("Official snapshot age outside research input window")
    for key in ("as_of_utc", "prediction_as_of_utc", "generated_at_utc"):
        if fdr.instant(payload[key]) > as_of:
            raise ValueError("FDR input after information cutoff")
    rounds, start = coherent_schedule(boot, fixtures, observed=as_of)
    if start is None:
        raise ValueError("No future gameweek")
    teams = _index(boot["teams"], "team")
    players = _index(boot["elements"], "player")
    if not players or any(type(p["team"]) is not int or p["team"] not in teams
                          or p["element_type"] not in (1, 2, 3, 4) for p in players.values()):
        raise ValueError("Invalid player roster")
    year = fdr.instant(rounds[1]["deadline_time"]).year
    season = f"{year}-{(year+1)%100:02d}"
    stop = min(38, start + horizon - 1)
    admitted = fdr.validated_rows(payload, fixtures, teams, now=as_of)
    by_club = defaultdict(list)
    pending = defaultdict(set)
    for fx in fixtures:
        week = fx["event"]
        if week is not None and not start <= week <= stop:
            continue
        fid, h, a = fx["id"], fx["team_h"], fx["team_a"]
        if fx["finished"] is not False or fx["started"] is not False:
            raise ValueError("Started or settled fixture in future schedule")
        if week is None or fx["kickoff_time"] is None:
            for gw in (range(start, stop+1) if week is None else (week,)):
                for tid in (h, a):
                    pending[tid, gw].add(fid)
            continue
        if fdr.instant(fx["kickoff_time"]) <= as_of:
            raise ValueError("Future fixture kickoff precedes information cutoff")
        for tid, opp, home in ((h, a, True), (a, h, False)):
            context = admitted.get((fid, tid))
            if context is None:
                raise ValueError(f"Canonical V5 FDR unavailable for fixture {fid}, team {tid}")
            by_club[tid, week].append((fid, opp, home, context))
    rows, weekly = [], []
    for pid, player in sorted(players.items()):
        tid = player["team"]
        mins, confidence, _ = model.xmins_estimate(player)
        for gw in range(start, stop+1):
            matches = sorted(by_club[tid, gw], key=lambda x: x[0])
            points = []
            for fid, opp, home, context in matches:
                projection = model.fixture_projection(
                    player, teams[tid], teams[opp], context["fdr"], mins, home,
                    is_next=(gw == start), fixture_context=context)
                points.append(float(projection["xpts"]))
                rows.append(dict(player_id=pid, team_id=tid, fixture_id=fid,
                                 gameweek=gw, expected_minutes=mins, **projection))
            unknown = bool(pending[tid, gw])
            weekly.append(dict(player_id=pid, team_id=tid, gameweek=gw,
                               fixture_count=len(matches),
                               coverage="pending" if unknown else "complete" if matches else "blank",
                               expected_minutes=None if unknown else mins * len(matches),
                               xpts=None if unknown else round(sum(points), 2),
                               minutes_confidence=confidence))
    return dict(metadata=dict(model_id=MODEL_ID, source_blob=MODEL_BLOB,
                              fdr_validator_blob=FDR_BLOB, snapshot_sha256=snapshot_hash,
                              season=season, start_gameweek=start, through_gameweek=stop,
                              target_deadline=rounds[start]["deadline_time"],
                              information_cutoff=as_of.isoformat(),
                              official_observed_at=observed.isoformat(),
                              scope="research_snapshot_replay",
                              input_mode="website_default_pool_no_summaries_or_overrides",
                              production_release_enabled=False, promotion_allowed=False),
                player_fixture=rows, player_gameweek=weekly)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--horizon", type=int, default=10)
    args = parser.parse_args()
    doc = run_snapshot(json.loads(args.input.read_bytes()), model_id=args.model,
                       horizon=args.horizon)
    data = canonical(doc) + b"\n"
    with args.output.open("xb") as stream:
        stream.write(data)


if __name__ == "__main__":
    main()
