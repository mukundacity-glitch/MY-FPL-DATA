"""Freeze and score live, mean-only player forecasts against settled FPL results."""
import argparse
from datetime import datetime, timezone
from collections import Counter
import gzip
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path

from .fdr_cycle import _write_once, canonical, HASH
from .metrics import mae, rmse
from ..ingestion.official_team_feed import fetch
from ..ingestion.point_in_time import instant
from ..publishing.player_estimates_shadow import build_player_estimates


def _keys(rows, key):
    out = {}
    for row in rows:
        ref = row[key]
        if type(ref) is not int or ref <= 0 or ref in out:
            raise ValueError("Invalid or duplicated player identity")
        out[ref] = row
    return out


def score_player_estimates(forecast, *, event, outcomes, settled_at):
    """Score exact archived players; never fill missing projections or outcomes."""
    meta = forecast["metadata"]
    target = meta["gameweek"]
    if (event["id"] != target or event["data_checked"] is not True or event["finished"] is not True
            or not instant(meta["observed_at"]) <= instant(meta["generated_at"])
            < instant(meta["target_deadline"]) < instant(settled_at)
            or instant(event["deadline_time"]) != instant(meta["target_deadline"])):
        return None
    if meta["availability"] != "means_only_no_distributions" or meta["production_release_enabled"] is not False:
        raise ValueError("Unexpected player forecast origin")
    predicted = _keys(forecast["players"],"player_id")
    actual = _keys(outcomes["elements"],"id")
    both, mins, positions, coverage = [], [], {}, Counter()
    for pid, row in predicted.items():
        if row["gameweek"] != target:
            raise ValueError("Forecast player has an unexpected gameweek")
        if pid not in actual:
            coverage["no_official_outcome"] += 1
            continue
        target_stats=actual[pid]["stats"]
        points, minutes = target_stats["total_points"],target_stats["minutes"]
        if type(points) is not int or type(minutes) is not int or minutes < 0:
            raise ValueError("Invalid official settled points or minutes")
        xp, mins_hat, base = row["xpts"],row["expected_minutes"],row["official_ep_next"]
        if any(type(x) not in (int,float) or not isfinite(x) for x in (xp, mins_hat)) or mins_hat < 0:
            raise ValueError("Invalid expected points or minutes")
        mins.append((mins_hat, minutes))
        if type(base) not in (int,float) or not isfinite(base):
            coverage["no_pre_deadline_comparator"] += 1
            continue
        pair=(xp,base,points)
        both.append(pair)
        positions.setdefault(row["position"],[]).append(pair)
    def metrics(rows):
        return dict(matched=len(rows), model_mae=mae((x,y) for x,_,y in rows) if rows else None,
                    model_rmse=rmse((x,y) for x,_,y in rows) if rows else None,
                    official_mae=mae((b,y) for _,b,y in rows) if rows else None,
                    official_rmse=rmse((b,y) for _,b,y in rows) if rows else None)
    return dict(gameweek=target,model=meta["model"],scheduled_deadline=meta["target_deadline"],
                coverage=dict(coverage),unforecast_official_players=len(actual.keys()-predicted.keys()),
                minutes_matched=len(mins),minutes_mae=mae(mins) if mins else None,
                paired=metrics(both),by_position={k:metrics(v) for k,v in sorted(positions.items())},
                promotion_allowed=False,production_release_enabled=False)


def _read_forecast(ledger,key):
    if not isinstance(key,str) or not HASH.fullmatch(key):
        raise ValueError("Invalid frozen player forecast digest")
    file=ledger/"forecasts"/(key+".json.gz")
    if file.is_symlink() or not file.is_file():
        raise ValueError("Frozen player estimates missing")
    body=gzip.decompress(file.read_bytes())
    if sha256(body).hexdigest()!=key:
        raise ValueError("Frozen player estimates changed")
    return json.loads(body)


def player_cycle(root, ledger, *, load=fetch):
    ledger=Path(ledger)
    raw, observed, source=load("bootstrap-static/")
    boot=json.loads(raw)
    events = _keys(boot["events"],"id")
    first_year=instant(events[1]["deadline_time"]).year
    season=f"{first_year}-{(first_year+1)%100:02}"
    scored=[]
    for index in sorted((ledger/"index"/season).glob("*.json")):
        pointer=json.loads(index.read_bytes())
        key=pointer["sha256"]
        if not isinstance(key,str) or not HASH.fullmatch(key):
            raise ValueError("Invalid frozen player forecast digest")
        scorepath=ledger/"scores"/f"{key}.json"
        if scorepath.exists():
            continue
        forecast=_read_forecast(ledger,key)
        target=forecast["metadata"]["gameweek"]
        if forecast["metadata"]["season"]!=season or index.name!=f"{target:02}.json":
            raise ValueError("Player index does not match forecast")
        event=events.get(target)
        if event is None or event["data_checked"] is not True or event["finished"] is not True:
            continue
        live, when, effective=load(f"event/{target}/live/")
        result=score_player_estimates(forecast,event=event,outcomes=json.loads(live),settled_at=min(source,effective).isoformat())
        if result is not None:
            evidence=sha256(live).hexdigest()
            immutable = {"event":target,"observed_at":when.isoformat(),
                         "bootstrap_sha256":sha256(raw).hexdigest(),"outcomes_sha256":evidence}
            slim = canonical({"event":event,"source":immutable,"elements":[
                {"id":r["id"],"stats":{k:r["stats"][k] for k in ("total_points","minutes")}}
                for r in json.loads(live)["elements"]]})
            final_id = sha256(slim).hexdigest()
            _write_once(ledger/"outcomes"/(final_id+".json.gz"),gzip.compress(slim,mtime=0))
            report = dict(result,forecast_sha256=key,settlement=immutable,settlement_sha256=final_id)
            if _write_once(scorepath,canonical(report)):
                scored.append(report)
    upcoming=[r["id"] for r in events.values() if r["is_next"] is True]
    if len(upcoming)>1:
        raise ValueError("Invalid number of upcoming gameweeks")
    stored=None
    if upcoming:
        index=ledger/"index"/season/f"{upcoming[0]:02}.json"
        if index.is_file():
            stored=json.loads(index.read_bytes())["sha256"]
            doc=_read_forecast(ledger,stored)
            if doc["metadata"]["season"]!=season or doc["metadata"]["gameweek"]!=upcoming[0]:
                raise ValueError("Frozen player forecast points to another edition")
        else:
            info=build_player_estimates(root,ledger/"bundles",load=load)
            if info["gameweek"]!=upcoming[0] or info["season"]!=season:
                raise ValueError("FPL advanced between captures; retry next scheduled check")
            stored=info["json_sha256"]
            src=ledger/"bundles"/stored/"player_estimates.json"
            body=src.read_bytes()
            if src.is_symlink() or sha256(body).hexdigest()!=stored:
                raise ValueError("Player estimates changed before freezing")
            if datetime.now(timezone.utc) >= instant(events[upcoming[0]]["deadline_time"]):
                raise ValueError("Player estimates missed the verified deadline")
            _write_once(ledger/"forecasts"/(stored+".json.gz"),gzip.compress(body,mtime=0))
            _write_once(index,canonical({"sha256":stored}))
    return dict(season=season,next_gameweek=upcoming[0] if upcoming else None,
                frozen_player_estimates_sha256=stored,scored=scored,production_release_enabled=False)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root",type=Path,default=Path("."))
    cli.add_argument("--ledger",type=Path,required=True)
    args=cli.parse_args()
    print(json.dumps(player_cycle(args.root,args.ledger),indent=2,allow_nan=False))


if __name__ == "__main__":
    main()
