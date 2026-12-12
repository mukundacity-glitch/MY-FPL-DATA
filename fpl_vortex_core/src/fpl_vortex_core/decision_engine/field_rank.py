"""Evaluate competing-manager trajectories using identical joint outcome draws.

This consumes a separately evidenced joint outcome generator and field cohort.
It does not synthesize a real top-rank population from overall ownership.
"""
from math import isfinite, fsum, log
from ..benchmark.transfer_replay import _lineup, legal_squad, legal_xi
from ..contracts.fpl_scoring import score_manager_picks
from ..ingestion.point_in_time import instant
from .planner import require, integer, CHIPS


def _route(route, market, outcomes, weeks):
    require(len(route)==len(weeks), "Incomplete route")
    total=0
    for gw, step in zip(weeks,route,strict=True):
        require(step["gameweek"]==gw,"Mixed route gameweeks")
        xi,bench=tuple(step["xi"]),tuple(step["bench"])
        require(len(xi)==11 and len(bench)==4 and len(set(xi+bench))==15
                and set(xi+bench)<=market.keys(),"Invalid route picks")
        legal_squad(xi+bench,market,carry_existing_club_overflow=True)
        require(legal_xi(xi,market),"Illegal original XI")
        cap,vice=step["captain"],step["vice"]
        require(cap!=vice and {cap,vice}<=set(xi),"Invalid route captaincy")
        chip=step["chip"]
        require(chip is None or chip in CHIPS,"Unknown chip")
        hit=integer(step["hit_points"],0)
        require(hit%4==0 and (chip not in ("wildcard","free_hit") or hit==0),
                "Invalid supplied hit deduction")
        actual=outcomes[gw]
        require(set(xi+bench)<=actual.keys(),"Missing shared player draw")
        for i in xi+bench:
            x=actual[i]
            require(type(x["points"]) is int and type(x["minutes"]) is int
                    and x["minutes"]>=0 and type(x["played"]) is bool
                    and (x["minutes"]==0 or x["played"]) and
                    (x["played"] or x["points"]==0),"Invalid player outcome")
        selected=_lineup(xi,bench,market,actual)
        final_bench=sorted(set(xi+bench)-set(selected))
        score=score_manager_picks("2026-27",selected,final_bench,captain=cap,vice=vice,
                    outcomes=actual,transfers_made=0,free_transfers=0,chip=chip)
        total+=score["net_points"]-hit
    return total


def simulate(*, own_points, routes, field, market, weeks, draws,
             target_rank=10000, field_scope="sample_cohort"):
    """Return exact within-cohort rank intervals, shared-draw route summaries.

    Field entries are distinct other managers with verified initial points and
    supplied future legal trajectories. The result is conditional on these
    trajectories and draws, not a population forecast. Full population scope
    is caller-declared, not independently authenticated by this function.
    """
    integer(target_rank,1)
    require(type(own_points) is int,"Invalid current points")
    weeks=tuple(weeks)
    require(bool(weeks) and weeks==tuple(range(weeks[0],weeks[0]+len(weeks)))
            and all(type(w) is int and 2<=w<=38 for w in weeks),"Invalid weeks")
    require(field_scope in ("sample_cohort","caller_declared_complete_field"),
            "Unknown field scope")
    require(isinstance(routes,dict) and bool(routes) and 1<=len(routes)<=100,
            "Invalid route collection")
    require(isinstance(field,list) and bool(field)
            and target_rank<=len(field)+1,"Insufficient competing cohort for target")
    require(len({f["sample_id"] for f in field})==len(field)
            and all(type(f["current_points"]) is int for f in field),
            "Duplicate or invalid field entry")
    require(isinstance(draws,list) and len(draws)>=100,"Insufficient joint draws")
    market={i:dict(p,club=p["team_id"]) for i,p in market.items()}
    output={name:[] for name in routes}
    for draw in draws:
        require(set(draw)==set(weeks),"Incomplete shared outcome draw")
        scores=[f["current_points"]+_route(f["steps"],market,draw,weeks) for f in field]
        scores.sort()
        from bisect import bisect_left,bisect_right
        for name,steps in routes.items():
            net=_route(steps,market,draw,weeks)
            total=own_points+net
            best=1+len(scores)-bisect_right(scores,total)
            worst=1+len(scores)-bisect_left(scores,total)
            output[name].append((net,best,worst))
    def percentile(values,q):
        values=sorted(values)
        return values[round((len(values)-1)*q)]
    summary={}
    for name, rows in output.items():
        n=len(rows); nets=[x[0] for x in rows]
        summary[name]=dict(mean_net_points=fsum(nets)/n,
            p10_net_points=percentile(nets,.1),p90_net_points=percentile(nets,.9),
            median_best_rank=percentile([x[1] for x in rows],.5),
            median_worst_rank=percentile([x[2] for x in rows],.5),
            conditional_strict_success_fraction=sum(x[2]<=target_rank for x in rows)/n,
            conditional_possible_success_fraction=sum(x[1]<=target_rank for x in rows)/n)
    return dict(scope="conditional_shared_draw_rank_scenarios",field_scope=field_scope,
                field_count=len(field),draw_count=len(draws),target_rank=target_rank,
                routes=summary,calibrated_rank_probability=None,
                limitations=["Rank is within supplied cohort, not extrapolated to missing managers.",
                             "Future trajectories and outcome draws are supplied, not authenticated here.",
                             "Ties bracket rank; actual FPL tie-breakers are not predicted."])


def assess_calibration(cases):
    """Score pre-existing probability forecasts against subsequent actual events."""
    require(isinstance(cases,list) and bool(cases),"No calibration evidence")
    seen=set(); values=[]
    for r in cases:
        key=r["case_id"]
        require(key not in seen,"Duplicate calibration case")
        seen.add(key)
        require(instant(r["forecast_at"])<instant(r["target_deadline"])<
                instant(r["settled_at"]),"Leaking calibration case")
        p,y=r["probability"],r["reached_target"]
        require(type(p) in (int,float) and isfinite(p) and 0<=p<=1
                and type(y) is bool,"Invalid calibration observation")
        values.append((p,int(y)))
    n=len(values)
    bins=[]
    for k in range(10):
        group=[(p,y) for p,y in values if min(9,int(p*10))==k]
        if group:
            bins.append(dict(bin=k,count=len(group),mean_prediction=fsum(p for p,y in group)/len(group),
                             observed_fraction=fsum(y for p,y in group)/len(group)))
    return dict(scope="supplied_historical_rank_probability_diagnostics",
                cases=n,brier=fsum((p-y)**2 for p,y in values)/n,
                log_loss=-fsum(y*log(max(p,1e-15))+(1-y)*log(max(1-p,1e-15)) for p,y in values)/n,
                reliability_bins=bins,promotion_allowed=False)
