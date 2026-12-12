"""Run a private, research-only manager planner from a verified local edition."""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
from verify_forecast import validate
from fpl_vortex_core.decision_engine.planner import plan_routes, integer, require


def build(directory, state, *, season, gameweek, deadline, horizon=5,
          beam_width=4, candidates_per_position=4, max_transfers=2):
    directory = Path(directory)
    receipt = validate(directory, season=season, gameweek=gameweek, deadline=deadline)
    raw = (directory/"current-predictions.json").read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    require(digest == receipt["forecast_sha256"], "Edition changed after validation")
    doc = json.loads(raw)
    require(state["season"] == season and state["gameweek"] == gameweek
            and state["forecast_sha256"] == digest, "Manager state edition mismatch")
    require(state.get("state_source") == "caller_verified_private_state",
            "Explicit private state provenance required; authentication is external")
    weeks = list(range(gameweek,min(39,gameweek+integer(horizon,1,10))))
    market = {}
    for p in doc["roster"]:
        pid = p["player_id"]
        require(pid not in market, "Duplicate roster identity")
        price = p["price"]*10
        require(abs(price-round(price)) < 1e-7, "Noninteger price tenths")
        market[pid] = dict(position=p["position"],team_id=p["team_id"],
                           price_tenths=round(price))
    points = {g:{} for g in weeks}
    seen = set()
    for p in doc["tables"]["player_gameweek"]:
        g,i = p["gameweek"],p["player_id"]
        if g not in points:
            continue
        require((g,i) not in seen and i in market, "Duplicate or unknown player forecast")
        seen.add((g,i))
        if p["coverage"] in ("complete","blank") and p["analytical_xpts"] is not None:
            points[g][i] = p["analytical_xpts"]
    eligible = set.intersection(*(set(points[g]) for g in weeks))
    candidates = {gameweek:{}}
    fh = [p["id"] for p in doc["decisions"]["generic_free_hit_draft"]["squad"]]
    if set(fh) <= eligible:
        candidates[gameweek]["free_hit"] = [fh]
    wc = doc["decisions"]["generic_wildcard_draft"]
    if wc["status"] == "ready":
        ids = [p["id"] for p in wc["result"]["squad"]]
        if set(ids) <= eligible:
            candidates[gameweek]["wildcard"] = [ids]
    result = plan_routes(state,market,points,weeks=weeks,chip_squads=candidates,
                         beam_width=beam_width,candidates_per_position=candidates_per_position,
                         max_transfers=max_transfers)
    return dict(forecast_sha256=digest,season=season,gameweek=gameweek,
                deadline=str(deadline),manager_state_authenticated_by_cli=False,
                supplied_chip_candidates={k:len(v) for k,v in candidates[gameweek].items()},
                **result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("edition","state","output"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--season",required=True)
    parser.add_argument("--gameweek",type=int,required=True)
    parser.add_argument("--deadline",type=datetime.fromisoformat,required=True)
    parser.add_argument("--horizon",type=int,default=5)
    parser.add_argument("--beam-width",type=int,default=4)
    parser.add_argument("--candidates-per-position",type=int,default=4)
    parser.add_argument("--max-transfers",type=int,default=2)
    a = parser.parse_args()
    state = json.loads(a.state.read_text())
    result = build(a.edition,state,season=a.season,gameweek=a.gameweek,deadline=a.deadline,
                   horizon=a.horizon,beam_width=a.beam_width,
                   candidates_per_position=a.candidates_per_position,max_transfers=a.max_transfers)
    payload = json.dumps(result,indent=2,allow_nan=False)+"\n"
    fd = os.open(a.output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w") as f:
        f.write(payload)


if __name__ == "__main__":
    main()
