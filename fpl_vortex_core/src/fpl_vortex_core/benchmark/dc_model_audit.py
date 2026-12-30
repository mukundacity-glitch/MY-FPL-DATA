"""Tune on earlier PL seasons, lock the candidate, then test on later match dates."""
import argparse
from collections import defaultdict
from datetime import date
import json
from pathlib import Path
import numpy as np
from scipy.stats import poisson

from ..ingestion.openfootball_history import normalize
from ..team_math.dc_audit import fit, probabilities, factors

VALIDATION=("2022-23","2023-24")
HOLDOUT=("2024-25","2025-26")
OPTIONS=[dict(half_life_days=h,penalty=p,complexity=c)
         for h in (60,120,240) for p,c in ((12,"pooled"),(12,"venue"),(30,"venue"))]


def reliability(probs,actual):
    rows=[]
    x,y=np.ravel(probs),np.ravel(actual)
    for i in range(10):
        which=(x>=i/10)&(x<((i+1)/10) if i<9 else x<=1)
        if which.any():
            rows.append(dict(lower=i/10,count=int(which.sum()),predicted=float(x[which].mean()),
                             observed=float(y[which].mean())))
    return rows


def score(records):
    goals=np.asarray([r[0] for r in records]); outcome=np.asarray([r[1] for r in records])
    cs=np.asarray([r[2] for r in records]); exact=np.asarray([r[3] for r in records])
    actual=np.asarray([r[4] for r in records])
    y=np.where(actual[:,0]>actual[:,1],0,np.where(actual[:,0]==actual[:,1],1,2))
    truth=actual[:,::-1]==0
    if np.any(exact<=0) or np.any(outcome[np.arange(len(y)),y]<=0):
        raise ValueError("Zero probability for a settled score")
    labels=np.eye(3)[y]
    return dict(fixtures=len(actual),goal_rmse=float(np.sqrt(np.mean((goals-actual)**2))),
                exact_score_log_loss=float(-np.log(exact).mean()),
                wdl_log_loss=float(-np.log(outcome[np.arange(len(y)),y]).mean()),
                wdl_brier=float(np.sum((outcome-labels)**2,axis=1).mean()),
                clean_sheet_brier=float(np.mean((cs-truth)**2)),
                clean_sheet_log_loss=float(-np.log(np.where(truth,cs,1-cs)).mean()),
                clean_sheet_calibration=reliability(cs,truth),
                wdl_calibration={k:reliability(outcome[:,i],labels[:,i]) for i,k in enumerate(("H","D","A"))})


def evaluate(rows, test, config=None):
    groups=defaultdict(list)
    roster=defaultdict(set)
    for r in rows:
        roster[r["season"]].update((r["home_club_id"],r["away_club_id"]))
        if r["season"] in test:
            groups[r["date_local"][:7]].append(r)
    records=[]; folds=[]
    for key, batch in sorted(groups.items()):
        cutoff=date.fromisoformat(key+"-01")
        train=[m for m in rows if m["date_local"]<cutoff.isoformat()]
        season=batch[0]["season"]; year=int(season[:4])
        prev=f"{year-1}-{year%100:02d}"
        # Current-season membership is known before its games; don't use any later goals.
        if config:
            run,rho,evidence=fit(train,cutoff,roster[season],previous_clubs=dict(current=roster[season],
                                                                          prior=roster[prev]),**config)
            home,away=run(batch)
        else:
            home,away=[np.full(len(batch),np.mean([m[k] for m in train])) for k in ("home_goals","away_goals")]
            rho=0; evidence={"fit_rows":len(train)}
        p,cs,eff=probabilities(home,away,rho)
        actual=np.asarray([(r["home_goals"],r["away_goals"]) for r in batch])
        x,y=actual.T
        exact=poisson.pmf(x,home)*poisson.pmf(y,away)*factors(home,away,eff,x,y)
        records.extend(zip(np.stack([home,away],axis=-1),p,cs,exact,actual,strict=True))
        folds.append(dict(cutoff=cutoff.isoformat(),latest_training=max(m["date_local"] for m in train),
                          first_prediction=min(r["date_local"] for r in batch),rows=len(batch),**evidence))
    return dict(metrics=score(records),folds=folds)


def run(doc):
    rows=doc["fixtures"]
    tuning=[(cfg,evaluate(rows,VALIDATION,cfg)["metrics"]["exact_score_log_loss"]) for cfg in OPTIONS]
    # All nine candidates were specified in advance; final choices use validation only.
    chosen=min(tuning,key=lambda x:x[1])[0]
    held=evaluate(rows,HOLDOUT,chosen)
    baseline=evaluate(rows,HOLDOUT)
    return dict(model="constrained_dc_research_v1",scope="historical_match_date_replay_only",
                production_release_enabled=False,promoted=False,selected_v3_changed=False,
                source_sha=doc["metadata"]["source"]["commit"],source_fixtures=len(rows),
                validation=VALIDATION,holdout=HOLDOUT,chosen=chosen,
                tuning=[dict(settings=c,exact_score_log_loss=s) for c,s in tuning],
                held_out_candidate=held,held_out_pooled_league_baseline=baseline,
                team_strength_uncertainty="conditional point estimates; no posterior propagation",
                red_card_policy="no blanket discount in challenger; normalized source has no dismissal events",
                promotion="requires paired validation against selected FDR and dated historical market quotes; neither supplied in this replay")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source",type=Path,required=True)
    cli.add_argument("--pins",type=Path,required=True)
    args=cli.parse_args()
    print(json.dumps(run(normalize(args.source,json.loads(args.pins.read_bytes()))),indent=2,allow_nan=False))
