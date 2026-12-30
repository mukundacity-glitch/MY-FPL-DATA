"""Score a frozen Phase 4 paired forecast against separately settled official outcomes.

The caller must authenticate the artifact SHA-256 against its pre-deadline
research run receipt and settle inputs through the existing official archive.
No historical forecasts are recreated and no model is promoted.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from math import fsum, isfinite, sqrt
from pathlib import Path

try:
    from .evaluate_forecasts import unpack, stamp, canonical, HORIZONS
    from .phase4_benchmark import V3, V5
except ImportError:
    from evaluate_forecasts import unpack, stamp, canonical, HORIZONS
    from phase4_benchmark import V3, V5


def index(rows, key):
    result={}
    for row in rows:
        ident=tuple(row[k] for k in key)
        if any(type(i) is not int or i<1 for i in ident) or ident in result:
            raise ValueError("Invalid or duplicate evaluation identity")
        result[ident]=row
    return result


def errors(rows):
    n=len(rows)
    if not n:
        return dict(matched=0,mae=None,rmse=None,bias=None)
    d=[p-y for p,y in rows]
    return dict(matched=n,mae=fsum(abs(v) for v in d)/n,
                rmse=sqrt(fsum(v*v for v in d)/n),bias=fsum(d)/n)


def score_pair(pack, settlements, horizon):
    m=pack["metadata"]
    if (m["scope"]!="prospective_paired_research_no_consumer_activation"
            or m["v3_model"]!=V3 or m["v5_model"]!=V5
            or m["scoring_season"]!=m["season"] or m["promotion_allowed"] is not False
            or m["production_release_enabled"] is not False
            or not stamp(m["information_cutoff"])<=stamp(m["calculated_at"])<stamp(m["deadline"])):
        raise ValueError("Inadmissible paired forecast")
    if type(horizon) is not int or horizon not in HORIZONS:
        raise ValueError("Unsupported horizon")
    origin=m["origin_gameweek"]
    if type(origin) is not int or not 1<=origin<=38:
        raise ValueError("Invalid forecast origin")
    weeks=range(origin,origin+horizon)
    if weeks[-1]>m["through_gameweek"] or weeks[-1]>38 or set(weeks)!=set(settlements):
        raise ValueError("Incomplete settled horizon")
    weekly=index(pack["player_gameweek"],("player_id","gameweek"))
    predicted=index(pack["player_fixture"],("player_id","fixture_id"))
    forecast_schedule=defaultdict(set)
    for (pid,fid),r in predicted.items():
        if (type(r["team_id"]) is not int or type(r["gameweek"]) is not int
                or (pid,r["gameweek"]) not in weekly):
            raise ValueError("Forecast fixture lacks weekly identity")
        forecast_schedule[pid,r["gameweek"]].add(fid)
    actual={}
    schedule=defaultdict(set)
    outcome_hashes={}
    for g in weeks:
        container=settlements[g]
        s=container["payload"]
        if (sha256(canonical(s)).hexdigest()!=container["sha256"] or s["season"]!=m["season"]
                or s["gameweek"]!=g or stamp(s["deadline"])<stamp(m["deadline"])
                or stamp(s["settled_at"])<=stamp(s["deadline"])
                or (g==origin and stamp(s["deadline"])!=stamp(m["deadline"]))):
            raise ValueError("Outcome chronology or identity differs")
        outcome_hashes[str(g)]=container["sha256"]
        for (fid,),f in index(s["fixtures"],("id",)).items():
            if f["event"]!=g or f["team_h"]==f["team_a"]:
                raise ValueError("Wrong settled fixture identity")
            for tid in (f["team_h"],f["team_a"]):
                schedule[g,tid].add(fid)
        for (pid,),r in index(s["players"],("player_id",)).items():
            if type(r["total_points"]) is not int or type(r["minutes"]) is not int or r["minutes"]<0:
                raise ValueError("Invalid settled points or minutes")
            actual[pid,g]=r
    ids={pid for pid,g in weekly if g in weeks}
    if not ids:
        raise ValueError("No forecast cohort")
    coverage=Counter()
    all_rows=[]
    for pid in sorted(ids):
        pairs=[]
        for g in weeks:
            p=weekly.get((pid,g))
            a=actual.get((pid,g))
            if p is None or a is None:
                coverage["missing_player_or_outcome"]+=1
                break
            if p["coverage"]=="pending":
                coverage["pending_prediction"]+=1
                break
            if p["coverage"] not in ("complete","blank"):
                raise ValueError("Invalid weekly coverage")
            ids0=p["fixture_ids"]
            known=set(ids0)
            if len(known)!=len(ids0) or known!=forecast_schedule[pid,g]:
                raise ValueError("Weekly and fixture forecasts differ")
            if (any(predicted[pid,fid]["team_id"]!=p["team_id"] for fid in known)
                    or (p["coverage"]=="blank")!= (not known)):
                raise ValueError("Forecast team or blank identity differs")
            if (known!=schedule[g,p["team_id"]] or not set(a["fixture_ids"])<=known
                    or (not known and a["minutes"]>0)):
                coverage["changed_fixture_or_club"]+=1
                break
            values=[p[k] for k in ("v3_xpts","v5_xpts","v3_xmins","v5_xmins")]
            if any(type(v) not in (int,float) or not isfinite(v) for v in values):
                raise ValueError("Nonfinite paired prediction")
            if any(not 0<=p[k]<=90*len(known) for k in ("v3_xmins","v5_xmins")):
                raise ValueError("Invalid paired minutes")
            # The original V5 weekly sum is rounded to 2 decimals.
            for name in ("v3_xpts","v5_xpts","v3_xmins","v5_xmins"):
                vals=fsum(predicted[pid,fid][name] for fid in known)
                if abs(vals-p[name])>(.00500001 if name=="v5_xpts" else 1e-7):
                    raise ValueError("Weekly and fixture numeric totals differ")
            pairs.append((p,a))
        if len(pairs)!=horizon:
            continue
        pos=pairs[0][0]["position"]
        if pos not in (1,2,3,4) or any(p["position"]!=pos for p,a in pairs):
            raise ValueError("Position identity differs")
        coverage["matched_players"]+=1
        row=dict(position=pos,player_id=pid,actual_points=sum(a["total_points"] for p,a in pairs),
            actual_minutes=sum(a["minutes"] for p,a in pairs))
        for name in ("v3_xpts","v5_xpts","v3_xmins","v5_xmins"):
            row[name]=fsum(p[name] for p,a in pairs)
        if horizon==1:
            ep=pairs[0][0].get("official_ep_next")
            if ep is not None and (type(ep) not in (int,float) or not isfinite(ep)):
                raise ValueError("Invalid official baseline")
            row["official_ep_next"]=ep
        all_rows.append(row)
    def metrics(rows):
        result={name:errors([(r[name],r[target]) for r in rows])
            for name,target in (("v3_xpts","actual_points"),("v5_xpts","actual_points"),
                                ("v3_xmins","actual_minutes"),("v5_xmins","actual_minutes"))}
        if horizon==1:
            subset=[r for r in rows if r["official_ep_next"] is not None]
            result["official_ep_next_matched"]={name:errors([(r[name],r["actual_points"]) for r in subset])
                for name in ("official_ep_next","v3_xpts","v5_xpts")}
        return result
    return dict(season=m["season"],origin_gameweek=origin,horizon=horizon,
        input_sha256=m["input_sha256"],outcome_sha256=outcome_hashes,
        coverage=dict(coverage,forecast_players=len(ids)),metrics=metrics(all_rows),
        positions={str(pos):metrics([r for r in all_rows if r["position"]==pos]) for pos in (1,2,3,4)},
        scope="single_origin_paired_settled_research",selection="retain_existing_incumbents",
        promotion_allowed=False,production_release_enabled=False)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--paired",type=Path,required=True)
    p.add_argument("--paired-sha256",required=True)
    p.add_argument("--settlements",type=Path,required=True)
    p.add_argument("--horizon",type=int,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    raw=a.paired.read_bytes()
    if sha256(raw).hexdigest()!=a.paired_sha256:
        raise ValueError("Wrong pre-deadline paired artifact digest")
    doc=json.loads(raw)
    origin=doc["metadata"]["origin_gameweek"]
    if a.horizon not in HORIZONS:
        raise ValueError("Unsupported horizon")
    outcomes={g:unpack(a.settlements/f"gw{g:02}.json.gz") for g in range(origin,origin+a.horizon)}
    result=dict(score_pair(doc,outcomes,a.horizon),paired_artifact_sha256=a.paired_sha256)
    with a.output.open("xb") as f:
        f.write(canonical(result)+b"\n")
    print(json.dumps(result,sort_keys=True))


if __name__=="__main__":
    main()
