"""Research-only shared fixture outcomes, preserving canonical marginal xPts.

An empirical conditional points law is tilted to the canonical expected value;
a Gaussian factor copula couples player results across fixtures and teams.
This is not a physical goal-event simulator or a validated population model.
"""
from collections import defaultdict
from math import isfinite, sqrt
import numpy as np
from scipy.special import ndtr, logsumexp
from .planner import require, integer, QUOTAS


def fit_marginal(samples, appearance, sixty, xpts):
    """Return exact appearance/60+ probabilities and tilted empirical laws.

    Samples are observed single-fixture (minutes, points) pairs, including
    negative points. No distribution is fabricated when evidence is inadequate.
    """
    require(all(type(v) in (int,float) and isfinite(v) for v in (appearance,sixty,xpts))
            and 0<=sixty<=appearance<=1,"Invalid canonical marginal")
    masses=(1-appearance,appearance-sixty,sixty)
    groups=[[],[],[]]
    for m,p in samples:
        integer(m,0,120)
        require(type(p) is int and (m>0 or p==0),"Invalid historical outcome")
        groups[0 if m==0 else 1 if m<60 else 2].append((m,p))
    groups[0]=[(0,0)]
    values=[]
    for idx,(mass,group) in enumerate(zip(masses,groups)):
        if mass:
            require(idx==0 or len(group)>=20,"Insufficient empirical conditional outcomes")
            v,counts=np.unique(np.array(group),axis=0,return_counts=True)
            values.append((mass,v,np.log(counts)))
        else:
            values.append(None)
    low=sum(x[0]*int(x[1][:,1].min()) for x in values if x is not None)
    high=sum(x[0]*int(x[1][:,1].max()) for x in values if x is not None)
    require(low-1e-8<=xpts<=high+1e-8,"xPts outside empirical support")
    def weights(x,tilt):
        logits=x[2]+tilt*x[1][:,1]
        return np.exp(logits-logsumexp(logits))
    def mean(t):
        return sum(x[0]*float(weights(x,t)@x[1][:,1]) for x in values if x is not None)
    a,b=-128.,128.
    for _ in range(64):
        mid=(a+b)/2
        if mean(mid)<xpts:a=mid
        else:b=mid
    t=(a+b)/2
    require(abs(mean(t)-xpts)<=1e-6,"Cannot reconcile empirical mean to canonical xPts")
    laws=[]
    for x in values:
        if x is None:
            laws.append(None)
            continue
        # Monotonic points quantile; minutes are carried jointly with points.
        order=np.lexsort((x[1][:,0],x[1][:,1]))
        cdf=np.cumsum(weights(x,t)[order]); cdf[-1]=1.
        laws.append((x[1][order],cdf))
    return masses,laws


def generate(doc, evidence, *, weeks, players, draws=1000, seed=202627,
             team_loading=.45, opponent_loading=.35, player_loading=.20):
    """Generate shared gameweek player outcomes for the requested player pool.

    Historical evidence is caller-supplied, season/rules matched, captured before
    forecast cutoff. Factor coefficients are explicitly research assumptions.
    Fixture scoring correlations: own-team positive, opposing attacking factor
    negative for GK/DEF, shared player effect across rounds. Appearance uses a
    separate player factor. Every draw is shared across all competing managers.
    """
    from ..ingestion.point_in_time import instant
    integer(draws,100,10000); integer(seed,0,2**32-1)
    weeks=tuple(weeks); ids=set(players)
    require(bool(weeks) and len(weeks)<=10 and len(weeks)==len(set(weeks))
            and weeks==tuple(range(weeks[0],weeks[0]+len(weeks))) and bool(ids),
            "Invalid simulation horizon or pool")
    require(all(type(i) is int and i>0 for i in ids),"Invalid requested identity")
    require(draws*len(ids)*len(weeks)<=2_000_000,"Joint draw memory limit exceeded")
    meta=doc["metadata"]
    cutoff=instant(meta["calculated_at"])
    require(evidence["season"]==meta["season"] and
            evidence["rules_version"]==meta["selected_math"]["scoring"] and
            instant(evidence["observed_at"])<=cutoff,
            "Empirical evidence season, rules or cutoff mismatch")
    require(all(type(x) in (int,float) and isfinite(x) and 0<=x<1
                for x in (team_loading,opponent_loading,player_loading))
            and team_loading**2+opponent_loading**2+player_loading**2<1,
            "Invalid copula loadings")
    hist=defaultdict(list); seen=set()
    for r in evidence["rows"]:
        key=(r["player_id"],r["fixture_id"])
        require(key not in seen and instant(r["settled_at"])<=instant(evidence["observed_at"])
                and r["position"] in QUOTAS,"Duplicate, late or invalid empirical row")
        seen.add(key); hist[r["position"]].append((r["minutes"],r["points"]))
    roster={r["player_id"]:r for r in doc["roster"]}
    require(ids<=roster.keys(),"Unknown requested player")
    team={r["fixture_id"]:r for r in doc["tables"]["team_fixture"]}
    weekly={(r["player_id"],r["gameweek"]):r for r in doc["tables"]["player_gameweek"]}
    counts=defaultdict(int); rows=[]
    for r in doc["tables"]["player_fixture"]:
        i,g=r["player_id"],r["gameweek"]
        if i not in ids or g not in weeks:continue
        f=team[r["fixture_id"]]; club=roster[i]["team_id"]
        require(f["gameweek"]==g and club in (f["home_team_id"],f["away_team_id"]),"Mixed fixture identity")
        opp=f["away_team_id"] if club==f["home_team_id"] else f["home_team_id"]
        rows.append((r,club,opp)); counts[i,g]+=1
    require(len({(r["player_id"],r["fixture_id"]) for r,_,_ in rows})==len(rows),"Duplicate player fixture")
    for i in ids:
        for g in weeks:
            w=weekly[i,g]
            require(w["coverage"] in ("complete","blank") and counts[i,g]==w["fixture_count"],
                    "Incomplete or pending forecast")
    rng=np.random.default_rng(seed)
    player_factor={i:rng.standard_normal(draws) for i in sorted(ids)}
    availability={i:rng.standard_normal(draws) for i in sorted(ids)}
    team_factors={}
    totals={(g,i):np.zeros(draws,dtype=np.int32) for g in weeks for i in sorted(ids)}
    minutes={(g,i):np.zeros(draws,dtype=np.int32) for g in weeks for i in sorted(ids)}
    residual=sqrt(1-team_loading**2-opponent_loading**2-player_loading**2)
    for r,club,opp in sorted(rows,key=lambda x:(x[0]["fixture_id"],x[0]["player_id"])):
        i,g,fid=r["player_id"],r["gameweek"],r["fixture_id"]
        pos=roster[i]["position"]
        masses,laws=fit_marginal(hist[pos],r["appearance_probability"],
                  r["sixty_minute_probability"],r["analytical_xpts"])
        for t in (club,opp):
            if (fid,t) not in team_factors:team_factors[fid,t]=rng.standard_normal(draws)
        au=ndtr(player_loading*availability[i]+sqrt(1-player_loading**2)*rng.standard_normal(draws))
        category=np.searchsorted(np.cumsum(masses),au,side="right").clip(0,2)
        sign=-1 if pos in ("GK","DEF") else 1
        # Attackers share own attacking upside. Defenders share opponent
        # suppression and own-team performance. Not an exact scoring-event model.
        u=ndtr(team_loading*team_factors[fid,club]+sign*opponent_loading*team_factors[fid,opp]
               +player_loading*player_factor[i]+residual*rng.standard_normal(draws))
        for k,law in enumerate(laws):
            if law is None:continue
            mask=category==k
            vals,cdf=law
            selected=vals[np.searchsorted(cdf,u[mask],side="right").clip(0,len(vals)-1)]
            minutes[g,i][mask]+=selected[:,0]; totals[g,i][mask]+=selected[:,1]
    result=[]
    for k in range(draws):
        result.append({g:{i:dict(points=int(totals[g,i][k]),minutes=int(minutes[g,i][k]),
                   played=bool(minutes[g,i][k]>0)) for i in sorted(ids)} for g in weeks})
    return dict(scope="research_empirical_marginals_gaussian_factor_copula",seed=seed,
                assumptions=dict(team_loading=team_loading,opponent_loading=opponent_loading,
                                 player_loading=player_loading),draws=result,
                calibrated_rank_probability=None)
