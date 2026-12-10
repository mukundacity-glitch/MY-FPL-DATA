"""Three-season, reconstructed xPts challenger benchmark on pinned FPL outcomes.

This is not an authenticated deadline replay or full incumbent reproduction.
No retrospective xP, price, ownership, injuries, fixture difficulty, or future
roster enters model inputs. Official settled points retain their season rules.
"""
from argparse import ArgumentParser
from collections import defaultdict
from hashlib import sha1
from pathlib import Path
import json
import math

import numpy as np
import pandas as pd

from .metrics import moving_block_ci

SOURCE_COMMIT = "7ca01d3821a68ced454cd1f2195be40ed697629b"
PINS = {
    "2022-23": ("2b3289dc89cd164bb569b70581a222c01caec665","3f0764fccf3895fcd286938d94de2d27ab39e0bb"),
    "2023-24": ("5dc883d5054b2a396a62b23654dcbc39a9ac39a9","6c5be4a2b0a588d81610e0ea8aac857910210220"),
    "2024-25": ("78929214a84081b841d94fa339bf67b7dedbb660","d7d3dd975379862642c317768751d65a693a4da4"),
}
HORIZONS = (1,3,5,6,8,10)
POSITIONS = ("GK","DEF","MID","FWD")
OBS = ("total_points","minutes","expected_goals","expected_assists",
       "goals_scored","assists","bonus","clean_sheets","starts")
MODELS = ("last5","recency_weighted","xgboost","lightgbm","hybrid")
EVIDENCE = "historical_reconstruction"


def read_pinned(path, digest, columns):
    raw = Path(path).read_bytes()
    if sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()!=digest:
        raise ValueError(f"Historical source bytes differ: {path}")
    return pd.read_csv(path,usecols=list(columns))


def observations(root, season):
    folder=Path(root)/"data"/season
    players=read_pinned(folder/"gws/merged_gw.csv",PINS[season][0],
                        ("position","element","fixture","GW","kickoff_time",*OBS))
    fixtures=read_pinned(folder/"fixtures.csv",PINS[season][1],
                         ("event","id","kickoff_time","finished"))
    players["position"]=players.position.replace({"GKP":"GK"})
    players=players.loc[players.position.isin(POSITIONS)].copy()
    for name in ("element","fixture","GW",*OBS):
        players[name]=pd.to_numeric(players[name],errors="raise")
    if players.duplicated(["element","fixture"]).any():
        raise ValueError("Duplicate historical player fixture")
    players["kickoff_time"]=pd.to_datetime(players.kickoff_time,utc=True,errors="raise")
    fixtures["kickoff_time"]=pd.to_datetime(fixtures.kickoff_time,utc=True,errors="raise")
    fixtures=fixtures.dropna(subset=["event","kickoff_time"])
    if fixtures.id.duplicated().any() or not fixtures.finished.eq(True).all():
        raise ValueError("Unsettled or duplicate calendar fixtures")
    matches=players.merge(fixtures,left_on="fixture",right_on="id",suffixes=("","_fixture"),
                          how="left",validate="many_to_one")
    if not (matches.GW.eq(matches.event)&matches.kickoff_time.eq(matches.kickoff_time_fixture)).all():
        raise ValueError("Historical fixture identities or dates disagree")
    # Rows with missing observed statistics are never converted to confirmed zeros.
    valid=np.isfinite(players[list(OBS)].to_numpy(float)).all(axis=1)
    valid &= players.minutes.between(0,90)
    # Exclude the entire player-GW when any fixture record is incomplete.
    invalid_keys=set(zip(players.loc[~valid,"element"],players.loc[~valid,"GW"]))
    invalid_count=int((~valid).sum())
    if invalid_keys:
        players=players.loc[[(pid,gw) not in invalid_keys for pid,gw in zip(players.element,players.GW)]].copy()
    rounds={}
    for g,group in players.groupby("GW"):
        rows=group.groupby("element")[list(OBS)].sum()
        pos=group.groupby("element").position.last()
        if group.groupby("element").position.nunique().gt(1).any():
            raise ValueError("Mixed position within historical gameweek")
        rounds[int(g)]={int(pid):(pos.loc[pid],row.to_numpy(float)) for pid,row in rows.iterrows()}
    calendar={int(g):(group.kickoff_time.min()-pd.Timedelta(hours=2),
                      group.kickoff_time.max()+pd.Timedelta(hours=6))
              for g,group in fixtures.groupby("event")}
    return rounds,calendar,dict(invalid_fixture_rows=invalid_count,excluded_player_gameweeks=len(invalid_keys))


def feature_rows(rounds, calendar, origin):
    """Only completed prior rounds determine the candidate universe and features."""
    deadline=calendar[origin][0]
    past=[g for g in sorted(rounds) if g<origin and g in calendar and calendar[g][1]<deadline]
    if len(past)<5:
        return {}
    out={}
    for pid,(position,_) in rounds[past[-1]].items():
        recent=[]
        for g in reversed(past[-10:]):
            if pid not in rounds[g]:
                break
            recent.append(rounds[g][pid][1])
        if len(recent)<5:
            continue
        arr=np.asarray(recent)
        short=arr[:5].mean(axis=0)
        long=arr.mean(axis=0)
        weights=.85**np.arange(len(arr))
        weighted=np.average(arr,weights=weights,axis=0)
        features=np.r_[short,long,weighted,[int(position==p) for p in POSITIONS]]
        out[pid]=(position,features,float(short[0]),float(weighted[0]))
    return out


def targets_for_window(rounds, calendar, origin, horizon, ids):
    weeks=list(range(origin,origin+horizon))
    if weeks[-1]>38 or any(g not in rounds or g not in calendar for g in weeks):
        return {},None
    available=max(calendar[g][1] for g in weeks)
    result={}
    for pid in ids:
        if all(pid in rounds[g] for g in weeks):
            result[pid]=sum(float(rounds[g][pid][1][0]) for g in weeks)
    return result,available


def evaluate_season(rounds, calendar, season, horizon):
    import xgboost as xgb
    import lightgbm as lgb

    cache={}
    for origin in sorted(calendar):
        if origin+horizon-1>38:
            continue
        features=feature_rows(rounds,calendar,origin)
        if features:
            targets,settled=targets_for_window(rounds,calendar,origin,horizon,features)
            cache[origin]=(features,targets,settled)
    predictions=[]
    coverage=[]
    decisions=[]
    for origin,(features,targets,settled) in cache.items():
        cutoff=calendar[origin][0]
        train=[(p[1],ys[pid]) for old,(xs,ys,stamp) in cache.items()
               if old+horizon-1<origin and stamp is not None and stamp<cutoff
               for pid,p in xs.items() if pid in ys]
        # Forecast candidates are determined before any target availability check.
        ids=sorted(features)
        if len(train)<500:
            coverage.append(dict(origin=origin,forecast_candidates=len(ids),reason="insufficient_settled_training"))
            continue
        X=np.asarray([p for p,_ in train])
        y=np.asarray([v for _,v in train])
        test=np.asarray([features[pid][1] for pid in ids])
        # Fixed preregistered hyperparameters; no tuning against test outcomes.
        xb=xgb.train(dict(objective="reg:squarederror",max_depth=3,eta=.05,
                          subsample=.85,colsample_bytree=.85,nthread=1,seed=271828,
                          tree_method="hist"),xgb.DMatrix(X,label=y),num_boost_round=48)
        lb=lgb.train(dict(objective="regression",num_leaves=15,learning_rate=.05,
                          min_data_in_leaf=30,num_threads=1,seed=271828,verbosity=-1,
                          deterministic=True,force_col_wise=True),
                     lgb.Dataset(X,label=y),num_boost_round=48)
        a,b=xb.predict(xgb.DMatrix(test)),lb.predict(test,num_threads=1)
        last=np.asarray([features[pid][2]*horizon for pid in ids])
        rec=np.asarray([features[pid][3]*horizon for pid in ids])
        estimates=np.column_stack([last,rec,a,b,(a+b+rec)/3])
        if not np.isfinite(estimates).all():
            raise ValueError("Nonfinite model predictions")
        # Pick captains using the full prediction universe, before joining labels.
        captains={model:ids[int(np.argmax(estimates[:,j]))] for j,model in enumerate(MODELS)}
        # Only now join the independently calculated settlement.
        paired=[i for i,pid in enumerate(ids) if pid in targets]
        coverage.append(dict(origin=origin,forecast_candidates=len(ids),paired=len(paired),
                             missing_settlements=len(ids)-len(paired),training_rows=len(train)))
        if horizon==1:
            decisions.append(dict(origin=origin,points={m:targets.get(pid) for m,pid in captains.items()}))
        for i in paired:
            pid=ids[i]
            predictions.append(dict(season=season,origin_gw=origin,horizon=horizon,entity_id=pid,
                position=features[pid][0],evidence_class=EVIDENCE,rules_version=season,
                actual=targets[pid],predictions=dict(zip(MODELS,map(float,estimates[i]),strict=True))))
    truncated=[g for g in calendar if g+horizon-1>38]
    return predictions,coverage,sorted(truncated),decisions


def summarize(rows, horizon):
    groups=defaultdict(list)
    for row in rows:
        groups[row["season"],row["origin_gw"]].append(row)
    if not rows:
        return None
    actual=np.asarray([r["actual"] for r in rows])
    out={}
    for model in MODELS:
        pred=np.asarray([r["predictions"][model] for r in rows])
        base=np.asarray([r["predictions"]["last5"] for r in rows])
        errors=pred-actual
        baseline_abs=np.abs(base-actual)
        model_abs=np.abs(errors)
        position={}
        for pos in POSITIONS:
            mask=np.asarray([r["position"]==pos for r in rows])
            if mask.any():
                position[pos]=dict(rows=int(mask.sum()),mae=float(model_abs[mask].mean()),
                                   rmse=float(np.sqrt(np.mean(errors[mask]**2))))
        blocks={k:[abs(r["predictions"]["last5"]-r["actual"])-abs(r["predictions"][model]-r["actual"])
                   for r in v] for k,v in groups.items()}
        ci=moving_block_ci(blocks,horizon=horizon,replicates=400)
        top_hits=[]
        for group in groups.values():
            n=min(10,len(group))
            if n<10:
                continue
            ranked=sorted(group,key=lambda r:(-r["predictions"][model],r["entity_id"]))
            top=sorted(group,key=lambda r:(-r["actual"],r["entity_id"]))
            top_hits.append(len({r["entity_id"] for r in ranked[:n]}&{r["entity_id"] for r in top[:n]})/n)
        out[model]=dict(rows=len(rows),origins=len(groups),mae=float(model_abs.mean()),
                        rmse=float(np.sqrt(np.mean(errors**2))),
                        relative_mae_gain_vs_last5=float(1-model_abs.mean()/baseline_abs.mean()) if baseline_abs.mean()>0 else None,
                        paired_ci95_vs_last5=ci,positions=position,
                        top10_hit_rate=float(np.mean(top_hits)) if top_hits else None,
                        top10_scope="matched_settled_cohort",mean_captain_points=None)
    return out


def attach_captains(metrics, decisions):
    if metrics is None:
        return
    for model,row in metrics.items():
        points=[d["points"][model] for d in decisions if d["points"][model] is not None]
        row["mean_captain_points"]=float(np.mean(points)) if points else None
        row["captain_decisions"]=len(decisions)
        row["captain_missing_outcome"]=len(decisions)-len(points)


def run(root):
    result=dict(source_commit=SOURCE_COMMIT,source_blob_pins=PINS,evidence_class=EVIDENCE,
        incumbent_comparison="not_available: full original model and deadline input history not reconstructed",
        season_rules="official archived settled total_points; never rescored",
        cutoff_proxy="first kickoff minus two hours; prior label settlement last kickoff plus six hours",
        missing_fields="no injury, transfer, price, market, or contemporaneous schedule imputation",
        promotion_allowed=False,production_release_enabled=False,horizons={})
    all_rows=defaultdict(list)
    all_decisions=[]
    for season in PINS:
        rounds,calendar,source_coverage=observations(root,season)
        for h in HORIZONS:
            rows,coverage,truncated,decisions=evaluate_season(rounds,calendar,season,h)
            all_decisions.extend(decisions)
            metrics=summarize(rows,h)
            attach_captains(metrics,decisions)
            all_rows[h].extend(rows)
            item=result["horizons"].setdefault(str(h),dict(seasons={}))
            item["seasons"][season]=dict(metrics=metrics,coverage=coverage,source_coverage=source_coverage,
                                         truncated_origins_excluded=truncated)
    for h in HORIZONS:
        result["horizons"][str(h)]["pooled"]=summarize(all_rows[h],h)
    attach_captains(result["horizons"]["1"]["pooled"],all_decisions)
    return result


def main():
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--data",type=Path,required=True)
    cli.add_argument("--output",type=Path,required=True)
    args=cli.parse_args()
    report=run(args.data)
    args.output.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps({h:{m:{k:r[k] for k in ("rows","mae","rmse","top10_hit_rate")}
        for m,r in (v["pooled"] or {}).items()} for h,v in report["horizons"].items()},indent=2))


if __name__=="__main__":
    main()
