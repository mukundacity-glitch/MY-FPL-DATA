"""Separate descriptive fixture-adjusted xG analytics, not a selected forecast.

Adapts the existing Day 3 four venue-specific strengths, 20 fixed-point iterations,
four-match shrinkage, geometric recentering and denominator floors to equally
weighted current-season NPxG. Penalties are observed residuals, never opponent
adjusted. No player, forecast or availability model is changed.
"""
from collections import defaultdict
from datetime import timedelta
from math import exp, fsum, isfinite, log, sqrt
from statistics import mean
from ..ingestion.point_in_time import instant

ITERATIONS = 20
PRIOR_MATCHES = 4.0
MIN_STRENGTH = 0.20
MAX_STRENGTH = 3.0
MIN_BASELINE = 0.05
MIN_BACKTEST_MATCHES = 4
COMPLETION_BUFFER = timedelta(hours=3)


def _number(x):
    return type(x) in (int, float) and isfinite(x) and x >= 0


def _matches(clubs):
    """Validate complete reciprocal fixture evidence, keeping missingness explicit."""
    ids = [t["team_id"] for t in clubs["teams"]]
    if len(set(ids)) != len(ids) or not ids:
        raise ValueError("Duplicate or empty club roster")
    roster = set(ids)
    eligible = [r for r in clubs["match_observations"] if r["settlement"] == "settled"]
    seen = set()
    matched = []
    for r in eligible:
        if r["fixture_id"] in seen or r["home_team_id"] == r["away_team_id"] or not {
                r["home_team_id"],r["away_team_id"]}.issubset(roster):
            raise ValueError("Duplicate or invalid fixture identity")
        seen.add(r["fixture_id"])
        instant(r["kickoff_utc"])
        if not r["provider_confirmed"]:
            continue
        fields = [r.get(s+"_"+k) for s in ("home","away")
                  for k in ("xg","npxg","penalty_xg")]
        if any(v is None for v in fields):
            continue
        if not all(map(_number, fields)):
            raise ValueError("Invalid xG component")
        if any(abs(r[s+"_xg"]-r[s+"_npxg"]-r[s+"_penalty_xg"]) > 1e-8 for s in ("home","away")):
            raise ValueError("Penalty and non-penalty xG do not reconcile")
        matched.append(r)
    return ids, eligible, sorted(matched,key=lambda r:(instant(r["kickoff_utc"]),r["fixture_id"]))


def _shrink(values):
    # Original Day 3 prior-equivalent formula with unit match weights.
    return (fsum(values)+PRIOR_MATCHES)/(len(values)+PRIOR_MATCHES)


def _recenter(strength):
    values = {k:max(MIN_STRENGTH,v) for k,v in strength.items()}
    gm = exp(mean(log(v) for v in values.values()))
    return {k:max(MIN_STRENGTH,min(MAX_STRENGTH,v/gm)) for k,v in values.items()}


def fit(rows, ids, *, opponent_adjust=True):
    """Same four venue-strength update equations as Day 3, for observed NPxG."""
    if not rows:
        raise ValueError("No complete match evidence")
    mu = {s:mean(r[s+"_npxg"] for r in rows) for s in ("home","away")}
    if min(mu.values()) <= 0:
        raise ValueError("League venue NPxG baseline is not positive")
    penalty = {s:mean(r[s+"_penalty_xg"] for r in rows) for s in ("home","away")}
    strength = {(tid,v,k):1.0 for tid in ids for v in ("home","away")
                for k in ("attack","defence")}
    for _ in range(ITERATIONS if opponent_adjust else 1):
        ratios = defaultdict(list)
        for r in rows:
            for side,other in (("home","away"),("away","home")):
                t,o = r[side+"_team_id"],r[other+"_team_id"]
                od = strength[o,other,"defence"] if opponent_adjust else 1.0
                oa = strength[o,other,"attack"] if opponent_adjust else 1.0
                ratios[t,side,"attack"].append(r[side+"_npxg"]/max(MIN_BASELINE,mu[side]*od))
                ratios[t,side,"defence"].append(r[other+"_npxg"]/max(MIN_BASELINE,mu[other]*oa))
        updated = {k:_shrink(ratios[k]) for k in strength}
        for v in ("home","away"):
            for k in ("attack","defence"):
                subset = _recenter({tid:updated[tid,v,k] for tid in ids})
                strength.update({(tid,v,k):val for tid,val in subset.items()})
    return strength,mu,penalty


def _adjust(row, side, state):
    other = "away" if side == "home" else "home"
    strength,mu,_ = state
    opponent = row[other+"_team_id"]
    neutral = mean(mu.values())
    # Original opponent division; additionally rescale both venues to the
    # arithmetic neutral league baseline. Add the observed penalty component once.
    af = row[side+"_npxg"]/max(MIN_STRENGTH,strength[opponent,other,"defence"])*neutral/mu[side]
    df = row[other+"_npxg"]/max(MIN_STRENGTH,strength[opponent,other,"attack"])*neutral/mu[other]
    return af,df,af+row[side+"_penalty_xg"],df+row[other+"_penalty_xg"]


def _prediction(row, state):
    strength,mu,penalty = state
    h,a = row["home_team_id"],row["away_team_id"]
    return (mu["home"]*strength[h,"home","attack"]*strength[a,"away","defence"]+penalty["home"],
            mu["away"]*strength[a,"away","attack"]*strength[h,"home","defence"]+penalty["away"])


def _metrics(actual, predicted):
    if not actual:
        return None
    errors = [p-a for a,p in zip(actual,predicted,strict=True)]
    return dict(n=len(errors),mae=mean(abs(e) for e in errors),
                rmse=sqrt(mean(e*e for e in errors)),bias=mean(errors))


def backtest(rows, ids, events):
    """Retrospective chronological reconstruction, NOT strict point-in-time proof.

    Every target round uses only earlier completed matches before its deadline
    (three-hour completion buffer), no target outcomes enter fitting. Compare
    identical venue/shrinkage baselines with and without opponent iteration.
    """
    deadlines = {e["id"]:instant(e["deadline_time"]) for e in events}
    results = []
    for gw in sorted({r["gameweek"] for r in rows}):
        targets = [r for r in rows if r["gameweek"]==gw]
        cutoff = deadlines.get(gw)
        if cutoff is None or any(instant(r["kickoff_utc"])<cutoff for r in targets):
            continue
        train = [r for r in rows if r["gameweek"] < gw
                 and instant(r["kickoff_utc"])+COMPLETION_BUFFER < cutoff]
        counts = defaultdict(int)
        for r in train:
            counts[r["home_team_id"]]+=1
            counts[r["away_team_id"]]+=1
        if any(counts[t]<MIN_BACKTEST_MATCHES for t in ids):
            continue
        adjusted = fit(train,ids)
        baseline = fit(train,ids,opponent_adjust=False)
        for r in targets:
            results.append(dict(fixture_id=r["fixture_id"],gameweek=gw,
                cutoff_utc=cutoff.isoformat(),training_fixtures=len(train),
                actual_xg=[r["home_xg"],r["away_xg"]],
                actual_goals=[r["home_goals"],r["away_goals"]],
                adjusted=list(_prediction(r,adjusted)),baseline=list(_prediction(r,baseline))))
    actual = [x for r in results for x in r["actual_xg"]]
    goals = [x for r in results for x in r["actual_goals"]]
    metrics = {key:{"xg":_metrics(actual,[x for r in results for x in r[key]]),
                    "goals":_metrics(goals,[x for r in results for x in r[key]])}
               for key in ("adjusted","baseline")}
    return dict(method="chronological_reconstruction_not_original_point_in_time",
                min_training_matches_per_team=MIN_BACKTEST_MATCHES,
                completion_buffer_hours=3,fixture_count=len(results),
                gameweeks=sorted({r["gameweek"] for r in results}),metrics=metrics,
                matches=results,model_promotion=False)


def build(clubs, events):
    ids, eligible, rows = _matches(clubs)
    complete = len(rows)==len(eligible) and bool(rows)
    counts = defaultdict(int)
    actual = defaultdict(list)
    for r in eligible:
        for s in ("home","away"):
            counts[r[s+"_team_id"]]+=1
    for r in rows:
        for s in ("home","away"):
            actual[r[s+"_team_id"]].append(r)
    state = fit(rows,ids) if complete else None
    records=[]
    for r in rows if state else []:
        for side,other in (("home","away"),("away","home")):
            af,df,ax,dx=_adjust(r,side,state)
            records.append(dict(fixture_id=r["fixture_id"],gameweek=r["gameweek"],venue=side,
                team_id=r[side+"_team_id"],opponent_id=r[other+"_team_id"],
                raw_xg=r[side+"_xg"],raw_xgc=r[other+"_xg"],
                npxg=r[side+"_npxg"],npxgc=r[other+"_npxg"],
                penalty_xg=r[side+"_penalty_xg"],penalty_xgc=r[other+"_penalty_xg"],
                adjusted_npxg=af,adjusted_npxgc=df,adjusted_xg=ax,adjusted_xgc=dx))
    teams=[]
    for t in clubs["teams"]:
        tid=t["team_id"]
        games=[r for r in records if r["team_id"]==tid]
        row=dict(team_id=tid,name=t["name"],matches=counts[tid],covered=len(actual[tid]))
        for k in ("raw_xg","raw_xgc","npxg","npxgc","penalty_xg","penalty_xgc",
                  "adjusted_npxg","adjusted_npxgc","adjusted_xg","adjusted_xgc"):
            row[k]=mean(r[k] for r in games) if games and len(games)==counts[tid] else None
        teams.append(row)
    for k,reverse in (("adjusted_xg",True),("adjusted_xgc",False)):
        ranked=sorted((t for t in teams if t[k] is not None),key=lambda t:(-t[k] if reverse else t[k],t["team_id"]))
        for rank,t in enumerate(ranked,1):
            t[k+"_rank"]=rank
    return dict(metadata=dict(schema_version="fixture-adjusted-team-v1",
        season=clubs["metadata"]["season"],generated_at=clubs["metadata"].get("generated_at"),
        settled_gameweeks=clubs["metadata"]["settled_gameweeks"],
        source_status="complete" if complete else "unavailable",
        source_tree=clubs["metadata"]["observed_xg"]["source_tree"],
        source_files_sha256=clubs["metadata"]["observed_xg"]["source_files_sha256"],
        expected_fixture_count=len(eligible),covered_fixture_count=len(rows),
        missing_fixture_ids=sorted({r["fixture_id"] for r in eligible}-{r["fixture_id"] for r in rows}),
        method="current-season descriptive Day 3 fixed-point adaptation; equal match weights; neutral venue; observed penalty residual unadjusted",
        units="xG per played match",iterations=ITERATIONS,prior_equivalent_matches=PRIOR_MATCHES,
        neutral_npxg=mean(state[1].values()) if state else None,
        venue_npxg=state[1] if state else None,production_forecast_changed=False),
        teams=teams,team_matches=records,
        backtest=backtest(rows,ids,events) if complete else None)
