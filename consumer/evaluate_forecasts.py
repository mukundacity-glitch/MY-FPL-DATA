"""Archive only the selected forecast and score it against official settled results."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile
from urllib.request import Request, urlopen

try:
    from .verify_forecast import validate, stamp
except ImportError:
    from verify_forecast import validate, stamp

API="https://fantasy.premierleague.com/api/"
HORIZONS=(1,3,5,6,8,10)

def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode()

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def unique(rows,key):
    result={}
    for r in rows:
        k=tuple(r[n] for n in key)
        if k in result:
            raise ValueError("Duplicate evaluation identity")
        result[k]=r
    return result

def write_atomic(path,raw):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".evaluation-",dir=path.parent) as tmp:
        stage=Path(tmp)/"data"
        stage.write_bytes(raw)
        if stage.read_bytes()!=raw:
            raise ValueError("Evaluation write-back mismatch")
        os.replace(stage,path)

def packed(payload):
    body=canonical(payload)
    return gzip.compress(canonical(dict(sha256=digest(body),payload=payload)),mtime=0)

def unpack(path):
    obj=json.loads(gzip.decompress(path.read_bytes()))
    if digest(canonical(obj["payload"]))!=obj["sha256"]:
        raise ValueError("Archived forecast or settlement checksum mismatch")
    return obj

def season_of(bootstrap):
    year=stamp(next(r["deadline_time"] for r in bootstrap["events"] if r["id"]==1)).year
    return f"{year}-{(year+1)%100:02d}"

def freeze(root, edition, *, bootstrap, now):
    """Keep one rolling pre-deadline edition per origin; never revise after deadline."""
    root,edition=Path(root),Path(edition)
    receipt=validate(edition,now=now)
    season=season_of(bootstrap)
    events=[r for r in bootstrap["events"] if stamp(r["deadline_time"])>now]
    if not events:
        raise ValueError("No upcoming official target")
    target=min(events,key=lambda r:stamp(r["deadline_time"]))
    gw=receipt["start_gameweek"]
    if season!=receipt["season"] or target["id"]!=gw or stamp(target["deadline_time"])!=stamp(receipt["target_deadline"]):
        raise ValueError("Official target changed before archive")
    if not re.fullmatch(r"\d{4}-\d{2}",season):
        raise ValueError("Invalid archive season")
    doc=json.loads((edition/"current-predictions.json").read_bytes())
    end=min(38,gw+9)
    weekly_fields=("player_id","team_id","position","gameweek","coverage","fixture_count",
                   "analytical_xpts","expected_minutes","expected_goals","expected_assists")
    optional_fields=("minutes_bins","p_min_0","p_min_1_59","p_min_60_89","p_min_90",
                     "appearance_any_probability","start_any_probability","sixty_any_probability",
                     "congestion_factor","rest_days","congestion_flags",
                     "points_mean","points_std","p10_points","p50_points","p90_points")
    team_fields=("fixture_id","gameweek","home_team_id","away_team_id","model_lambda_home",
                 "model_lambda_away","home_clean_sheet_probability","away_clean_sheet_probability",
                 "home_win_probability","draw_probability","away_win_probability")
    payload=dict(metadata={k:receipt[k] for k in ("season","start_gameweek","target_deadline",
          "calculated_at","forecast_sha256","engine_commit","provider_commit","selected_math","source_sha256",
          "run_id","run_attempt")},end_gameweek=end,
          players=[{**{k:r[k] for k in weekly_fields},
                    **{k:r[k] for k in optional_fields if k in r}}
                   for r in doc["tables"]["player_gameweek"] if r["gameweek"]<=end],
          fixtures=[{k:r[k] for k in team_fields} for r in doc["tables"]["team_fixture"] if r["gameweek"]<=end])
    path=root/"forecast_archive"/"selected"/season/f"gw{gw:02}.json.gz"
    if path.exists():
        old=unpack(path)["payload"]["metadata"]
        if (old["season"],old["start_gameweek"])!=(season,gw):
            raise ValueError("Archive origin mismatch")
        if stamp(old["target_deadline"])<=now:
            raise ValueError("Cannot revise a frozen pre-deadline edition")
        if stamp(old["calculated_at"])>=stamp(receipt["calculated_at"]):
            return path
    write_atomic(path,packed(payload))
    return path

def official_get(route):
    request=Request(API+route,headers={"User-Agent":"fpl-vortex-evaluation/1"})
    with urlopen(request,timeout=30) as response:
        raw=response.read(32*1024*1024+1)
    if len(raw)>32*1024*1024:
        raise ValueError("Official response too large")
    return json.loads(raw),digest(raw)

def settlement(root,season,event,fixtures,fixture_hash,load,now):
    gw=event["id"]
    if not (event["finished"] is True and event["data_checked"] is True and stamp(event["deadline_time"])<now):
        raise ValueError("Cannot score unsettled gameweek")
    path=root/"forecast_archive"/"settlements"/season/f"gw{gw:02}.json.gz"
    if path.exists():
        result=unpack(path)
        if (result["payload"]["season"],result["payload"]["gameweek"])!=(season,gw):
            raise ValueError("Settlement identity mismatch")
        return result
    rows=[f for f in fixtures if f["event"]==gw]
    if not rows or any(f["finished"] is not True or type(f["team_h_score"]) is not int
                       or type(f["team_a_score"]) is not int for f in rows):
        raise ValueError("Unsettled or incomplete official fixture outcomes")
    live,live_hash=load(f"event/{gw}/live/")
    actual=[]
    for p in live["elements"]:
        stats=p["stats"]
        values={k:stats[k] for k in ("total_points","minutes","goals_scored","assists")}
        if any(type(v) is not int for v in values.values()) or any(values[k]<0 for k in ("minutes","goals_scored","assists")):
            raise ValueError("Invalid official player outcome")
        actual.append(dict(player_id=p["id"],fixture_ids=sorted({r["fixture"] for r in p["explain"]}),**values))
    payload=dict(season=season,gameweek=gw,deadline=event["deadline_time"],settled_at=now.isoformat(),
        source_sha256={"live":live_hash,"fixtures":fixture_hash},players=actual,
        fixtures=[{k:f[k] for k in ("id","event","team_h","team_a","team_h_score","team_a_score")} for f in rows])
    unique(actual,("player_id",))
    unique(payload["fixtures"],("id",))
    write_atomic(path,packed(payload))
    return unpack(path)

def errors(pairs):
    if not pairs:
        return dict(matched=0,mae=None,rmse=None,bias=None)
    e=[a-b for a,b in pairs]
    return dict(matched=len(e),mae=math.fsum(map(abs,e))/len(e),
                rmse=math.sqrt(math.fsum(x*x for x in e)/len(e)),bias=math.fsum(e)/len(e))

def score(archive, outcomes, horizon):
    """No fitting, no forecasts fabricated, no score on changed or pending schedule."""
    p=archive["payload"]
    m=p["metadata"]
    origin=m["start_gameweek"]
    weeks=list(range(origin,origin+horizon))
    if set(outcomes)!=set(weeks) or weeks[-1]>p["end_gameweek"]:
        raise ValueError("Incomplete horizon settlement")
    schedule=defaultdict(set)
    for r in p["fixtures"]:
        for team in (r["home_team_id"],r["away_team_id"]):
            schedule[r["gameweek"],team].add(r["fixture_id"])
    predicted=unique(p["players"],("player_id","gameweek"))
    teams=unique(p["fixtures"],("fixture_id",))
    actual={}
    actual_schedule=defaultdict(set)
    team_errors=[]
    clean=[]
    wdl=[]
    unmatched_fixtures=0
    for gw,container in outcomes.items():
        data=container["payload"]
        if data["season"]!=m["season"] or data["gameweek"]!=gw or stamp(data["deadline"])<stamp(m["target_deadline"]):
            raise ValueError("Outcome identity or chronology mismatch")
        if stamp(data["settled_at"])<=stamp(data["deadline"]):
            raise ValueError("Outcome predates settlement")
        actual.update({(r["player_id"],gw):r for r in data["players"]})
        for f in data["fixtures"]:
            for tid in (f["team_h"],f["team_a"]):
                actual_schedule[gw,tid].add(f["id"])
            pred=teams.get((f["id"],))
            if not pred or (pred["gameweek"],pred["home_team_id"],pred["away_team_id"])!=(gw,f["team_h"],f["team_a"]):
                unmatched_fixtures+=1
                continue
            h,a=f["team_h_score"],f["team_a_score"]
            team_errors.extend(((pred["model_lambda_home"],h),(pred["model_lambda_away"],a)))
            clean.extend(((pred["home_clean_sheet_probability"],int(a==0)),
                          (pred["away_clean_sheet_probability"],int(h==0))))
            probs=(pred["home_win_probability"],pred["draw_probability"],pred["away_win_probability"])
            actual_wdl=(int(h>a),int(h==a),int(h<a))
            wdl.append(math.fsum((x-y)**2 for x,y in zip(probs,actual_wdl)))
    forecast_ids={pid for pid,gw in predicted if gw in weeks}
    paired=defaultdict(list)
    coverage=defaultdict(int)
    mappings=(("xpts","analytical_xpts","total_points"),("xmins","expected_minutes","minutes"),
              ("xg","expected_goals","goals_scored"),("xa","expected_assists","assists"))
    for pid in sorted(forecast_ids):
        pairs=[]
        for gw in weeks:
            r=predicted.get((pid,gw))
            a=actual.get((pid,gw))
            if not r or not a:
                coverage["missing_player_or_outcome"]+=1
                break
            if r["coverage"]=="pending" or any(r[k] is None for _,k,_ in mappings):
                coverage["pending_prediction"]+=1
                break
            known=schedule[gw,r["team_id"]]
            observed=actual_schedule[gw,r["team_id"]]
            if known!=observed or r["fixture_count"]!=len(known) or (
                    a["fixture_ids"] and not set(a["fixture_ids"])<=known) or (
                    not known and a["minutes"]>0):
                coverage["changed_fixture_or_club"]+=1
                break
            pairs.append((r,a))
        if len(pairs)!=len(weeks):
            continue
        coverage["matched_players"]+=1
        for label,forecast_field,actual_field in mappings:
            paired[label].append((math.fsum(r[forecast_field] for r,a in pairs),
                                  math.fsum(a[actual_field] for r,a in pairs)))
    return dict(schema_version=1,season=m["season"],origin_gameweek=origin,horizon=horizon,
                target_deadline=m["target_deadline"],calculated_at=m["calculated_at"],
                lead_hours=(stamp(m["target_deadline"])-stamp(m["calculated_at"])).total_seconds()/3600,
                forecast_sha256=m["forecast_sha256"],archive_sha256=archive["sha256"],
                engine_commit=m["engine_commit"],outcome_sha256={str(gw):v["sha256"] for gw,v in outcomes.items()},
                coverage=dict(coverage,forecast_players=len(forecast_ids)),
                player={name:errors(paired[name]) for name,_,_ in mappings},
                team=dict(goals=errors(team_errors),clean_sheet_brier=math.fsum((a-b)**2 for a,b in clean)/len(clean) if clean else None,
                          wdl_brier_sum=math.fsum(wdl)/len(wdl) if wdl else None,
                          matched_fixtures=len(wdl),unmatched_official_fixtures=unmatched_fixtures),
                promotion_allowed=False,scope="prospective_selected_model_evaluation")

def run(root,edition,*,load=official_get,now=None):
    root=Path(root)
    bootstrap,_=load("bootstrap-static/")
    now=now or datetime.now(timezone.utc)
    season=season_of(bootstrap)
    path=freeze(root,edition,bootstrap=bootstrap,now=now)
    events={e["id"]:e for e in bootstrap["events"]}
    settled={g for g,e in events.items() if e["finished"] is True and e["data_checked"] is True}
    fixture_data=None
    settlements={}
    written=0
    for file in sorted(path.parent.glob("gw*.json.gz")):
        archive=unpack(file)
        meta=archive["payload"]["metadata"]
        origin=meta["start_gameweek"]
        if meta["season"]!=season or stamp(meta["target_deadline"])>=now:
            continue
        for h in HORIZONS:
            weeks=list(range(origin,origin+h))
            if weeks[-1]>archive["payload"]["end_gameweek"] or not set(weeks)<=settled:
                continue
            output=root/"reports"/"forecast_evaluation"/season/f"gw{origin:02}-h{h:02}.json"
            if output.exists():
                existing=json.loads(output.read_bytes())
                if existing["archive_sha256"]!=archive["sha256"]:
                    raise ValueError("A scored forecast was modified")
                continue
            if fixture_data is None:
                fixture_data=load("fixtures/")
            for gw in weeks:
                if gw not in settlements:
                    settlements[gw]=settlement(root,season,events[gw],*fixture_data,load,now)
            report=score(archive,{gw:settlements[gw] for gw in weeks},h)
            write_atomic(output,canonical(report)+b"\n")
            written+=1
    return dict(archive=path.relative_to(root).as_posix(),new_evaluation_reports=written)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("edition",type=Path)
    p.add_argument("--root",type=Path,default=Path("."))
    args=p.parse_args()
    print(json.dumps(run(args.root,args.edition),sort_keys=True))
