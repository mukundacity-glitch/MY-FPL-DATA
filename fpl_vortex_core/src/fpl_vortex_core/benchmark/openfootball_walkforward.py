"""Ten-season date-ordered team-only Poisson / Dixon-Coles research benchmark.

Independent implementation of the small-score Dixon-Coles adjustment, not
copied library code. This is a final-match-date replay, not a pre-deadline FPL
schedule reconstruction or proof that the historical data feed arrived on time.
"""
from collections import defaultdict
from itertools import groupby
from math import exp, fsum, log, sqrt
from pathlib import Path
import json

from ..ingestion.openfootball_history import SEASONS, read_archive

VALIDATION = ("2022-23","2023-24")
HOLDOUT = ("2024-25","2025-26")
WEIGHTS = tuple(i/10 for i in range(11))
RHOS = (0.0,-.025,-.05,-.075,-.10,-.125)
SOURCE = "https://doi.org/10.1111/1467-9876.00065"


def _match_prob(home,away):
    # 24 terms per marginal are ample for the permitted match-scoring ranges.
    def pmf(rate):
        result=[exp(-rate)]
        for n in range(1,24):
            result.append(result[-1]*rate/n)
        return result
    h,a=pmf(home),pmf(away)
    home_win=fsum(weight*fsum(a[:i]) for i,weight in enumerate(h))
    draw=fsum(x*y for x,y in zip(h,a,strict=True))
    away_win=fsum(weight*fsum(h[:i]) for i,weight in enumerate(a))
    total=fsum((home_win,draw,away_win))
    return tuple(x/total for x in (home_win,draw,away_win))


def _adjust(probs,home,away,rho):
    if min(1-home*away*rho,1+home*rho,1+away*rho,1-rho)<=0:
        raise ValueError("Dixon-Coles correction unsupported for fitted means")
    shift=home*away*rho*exp(-home-away)
    adjusted=(probs[0]+shift,probs[1]-2*shift,probs[2]+shift)
    if min(adjusted)<=0:
        raise ValueError("Invalid adjusted result probabilities")
    return adjusted


def rows_date_walkforward(matches):
    """Only strictly earlier local match days may contribute features."""
    order=sorted(matches,key=lambda m:(m["date_local"],m["fixture_id"]))
    league=[0,0,0]
    clubs=defaultdict(lambda:[0,0,0,0,0,0])
    rows=[]
    for day,group in groupby(order,key=lambda r:r["date_local"]):
        batch=list(group)
        if league[0]>=10:
            avg_h,avg_a=league[1]/league[0],league[2]/league[0]
            base=_match_prob(avg_h,avg_a)
            for m in batch:
                home,away=clubs[m["home_club_id"]],clubs[m["away_club_id"]]
                # Eight match-equivalents of league-average prior per venue.
                a=(home[1]+8*avg_h)/(home[0]+8)
                b=(away[5]+8*avg_h)/(away[3]+8)
                c=(away[4]+8*avg_a)/(away[3]+8)
                d=(home[2]+8*avg_a)/(home[0]+8)
                local_h,local_a=a*b/avg_h,c*d/avg_a
                y1,y2=m["home_goals"],m["away_goals"]
                rows.append(dict(season=m["season"],date_local=day,fixture_id=m["fixture_id"],
                            matches_seen=league[0],actual=(y1,y2),label=0 if y1>y2 else 1 if y1==y2 else 2,
                            base=base,local=_match_prob(local_h,local_a),base_goals=(avg_h,avg_a),
                            local_goals=(local_h,local_a)))
        # No same-date outcome reaches any prediction, even if rows were sorted differently.
        for m in batch:
            y1,y2=m["home_goals"],m["away_goals"]
            league[0]+=1
            league[1]+=y1
            league[2]+=y2
            home,away=clubs[m["home_club_id"]],clubs[m["away_club_id"]]
            home[0]+=1
            home[1]+=y1
            home[2]+=y2
            away[3]+=1
            away[4]+=y2
            away[5]+=y1
    return rows


def metrics(rows,weight,rho):
    def losses():
        for r in rows:
            local=_adjust(r["local"],*r["local_goals"],rho)
            p=tuple((1-weight)*a+weight*b for a,b in zip(r["base"],local,strict=True))
            scores=tuple((1-weight)*a+weight*b for a,b in zip(r["base_goals"],r["local_goals"],strict=True))
            y=r["label"]
            yield (-log(p[y]),fsum((x-float(i==y))**2 for i,x in enumerate(p)),
                   fsum((x-t)**2 for x,t in zip(scores,r["actual"],strict=True)))
    vals=list(losses())
    n=len(vals)
    return dict(fixtures=n, wdl_log_loss=fsum(v[0] for v in vals)/n,
                wdl_brier=fsum(v[1] for v in vals)/n,goals_rmse=sqrt(fsum(v[2] for v in vals)/(2*n)))


def evaluate(doc):
    if doc["metadata"]["schema_version"]!="openfootball-outcomes-v1":
        raise ValueError("Wrong historical team-only warehouse")
    rows=rows_date_walkforward(doc["fixtures"])
    warmup=[r for r in rows if r["season"] in SEASONS[:6]]
    vip=[r for r in rows if r["season"] in VALIDATION]
    unseen=[r for r in rows if r["season"] in HOLDOUT]
    if (not warmup or len(vip)!=760 or len(unseen)!=760
            or max(r["date_local"] for r in warmup)>=min(r["date_local"] for r in vip)
            or max(r["date_local"] for r in vip)>=min(r["date_local"] for r in unseen)):
        raise ValueError("Unusable temporal split")
    opt=min((metrics(vip,w,rho)["wdl_log_loss"],w,abs(rho),rho) for w in WEIGHTS for rho in RHOS)
    _,w,_,rho=opt
    return dict(mode="research_only_team_results_date_ordered",promotion_allowed=False,
                production_release_enabled=False,reference_method=SOURCE,
                initial_fit_seasons=list(SEASONS[:6]),validation_seasons=list(VALIDATION),held_out_seasons=list(HOLDOUT),
                all_source_fixtures=len(doc["fixtures"]),warmup_replay_fixtures=len(warmup),
                selected={"local_weight":w,"league_weight":1-w,"low_score_rho":rho,"objective":"validation wdl log loss"},
                validation_selected=metrics(vip,w,rho),
                holdout={"expanding_league_poisson":metrics(unseen,0,0),
                         "shrunk_team_poisson":metrics(unseen,1,0),
                         "validation_selected_blend":metrics(unseen,w,rho)},
                holdout_by_season={s:metrics([r for r in unseen if r["season"]==s],w,rho) for s in HOLDOUT},
                limitations=["Only team scorelines, not player forecasts or rule scoring",
                    "Assumes results become observable by the following match day; historical delivery receipts unavailable",
                    "No same-date scores used; no closing odds, retrospective xG, or claimed past FPL deadline snapshots",
                    "Same rows for the simple comparators; original FDR is not reproduced over these older seasons",
                    "Selection is research-only; no model is promoted"])


if __name__=="__main__":
    import argparse
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive",type=Path,required=True)
    cli.add_argument("--sha256",required=True)
    args=cli.parse_args()
    print(json.dumps(evaluate(read_archive(args.archive,expected_sha256=args.sha256)),sort_keys=True,indent=2))
