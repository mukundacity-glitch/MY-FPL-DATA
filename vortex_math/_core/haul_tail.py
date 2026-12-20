"""V6 research candidate for rare 15-point hauls.

Not wired to active bank metrics. Requires prior-only observations for a single
fixture round and same-edition P10 caps. No silent fallback or alternative model.
"""
from math import fsum, isfinite

PSEUDO_MINUTES = 450.0
EXPOSURE_PRIOR = 6.0
HALF_LIFE = 4.0
EPS = 1e-12

def xgi(s):
    a, b = float(s["expected_goals"]), float(s["expected_assists"])
    if not (isfinite(a) and isfinite(b) and a >= 0 and b >= 0):
        raise ValueError("Invalid historical attacking observation")
    return a+b


def opportunity_components(history, prior, gw):
    if not history or not prior or any(w >= gw for w,_ in history + prior):
        raise ValueError("Missing or future observation")
    return _player_opportunity(history, _pool_opportunity(prior), gw)


def _pool_opportunity(prior):
    p60_pool = fsum(s["minutes"] >= 60 for _,s in prior)/len(prior)
    pool_minutes = fsum(s["minutes"] for _,s in prior)
    if pool_minutes <= 0:
        raise ValueError("No prior exposure")
    pool_xgi90 = 90*fsum(xgi(s) for _,s in prior)/pool_minutes
    return p60_pool, pool_xgi90


def _player_opportunity(history, pool, gw):
    p60_pool, pool_xgi90 = pool
    # An exposure prior prevents one appearance from making an extreme prediction.
    weights = [2 ** (-(gw-1-w)/HALF_LIFE) for w,_ in history]
    p60 = (EXPOSURE_PRIOR*p60_pool+fsum(w*(s["minutes"]>=60) for w,(_,s) in zip(weights,history)))/(EXPOSURE_PRIOR+fsum(weights))
    minutes = fsum(w*s["minutes"] for w,(_,s) in zip(weights,history))
    attack = fsum(w*xgi(s) for w,(_,s) in zip(weights,history))
    rate = (90*attack+PSEUDO_MINUTES*pool_xgi90)/(minutes+PSEUDO_MINUTES)
    exposure = .05 + .95*p60
    return exposure, rate, pool_xgi90


def capped_normalize(risks, caps, target_mean):
    """Preserve an origin's pooled base rate subject to P15 <= P10 for every player."""
    if set(risks)!=set(caps) or not risks or type(target_mean) not in (int,float) or not isfinite(target_mean) or not 0<=target_mean<=1:
        raise ValueError("Invalid normalization inputs")
    if any(type(risks[k]) not in (int,float) or not isfinite(risks[k]) or risks[k]<=0 or type(caps[k]) not in (int,float) or not isfinite(caps[k]) or not 0<=caps[k]<=1 for k in risks):
        raise ValueError("Invalid risks or caps")
    total = min(target_mean*len(risks),fsum(caps.values()))
    if total==0:
        return dict.fromkeys(risks,0.0)
    lo,hi=0.0,max(caps[k]/risks[k] for k in risks)
    for _ in range(64):
        mid=(lo+hi)/2
        if fsum(min(caps[k],mid*risks[k]) for k in risks)<total: lo=mid
        else: hi=mid
    return {k:min(caps[k],hi*risks[k]) for k in risks}


def candidate_haul15(history_by_player, haul10_by_player, target_gameweek, *, single_fixture_round):
    """Return the opportunity × attack candidate, normalized to the prior
    population 15+ event rate and capped at same-edition P10 for coherence.
    Input cohort must contain only players with prior appearances; no target
    outcomes are admitted. This is an experimental, not approved release API.
    """
    if set(history_by_player) != set(haul10_by_player):
        raise ValueError("Candidate and P10 player cohorts differ")
    ids, prior = _validated_cohort(history_by_player, target_gameweek, single_fixture_round)
    base = fsum(s["total_points"] >= 15 for _,s in prior)/len(prior)
    risks = _linear_risks(history_by_player, ids, prior, target_gameweek)
    return capped_normalize(risks, haul10_by_player, base)


def _validated_cohort(history_by_player, target_gameweek, single_fixture_round):
    if single_fixture_round is not True:
        raise ValueError("Verified single-fixture round required")
    if type(target_gameweek) is not int or not 2<=target_gameweek<=38:
        raise ValueError("Invalid target gameweek")
    if not history_by_player or any(type(pid) is not int or pid <= 0 for pid in history_by_player):
        raise ValueError("Missing or invalid player cohort")
    ids=sorted(history_by_player)
    prior=[]
    for pid in ids:
        history=history_by_player[pid]
        weeks=[w for w,_ in history]
        if (type(pid) is not int or pid<=0 or not history or weeks!=sorted(set(weeks))
                or any(type(w) is not int or not 1<=w<target_gameweek for w in weeks)
                or any(type(s["minutes"]) is not int or not 0<=s["minutes"]<=90
                       or type(s["total_points"]) is not int for _,s in history)
                or not any(s["minutes"]>0 for _,s in history)):
            raise ValueError("Invalid player history or prior appearance")
        prior.extend(history)
    return ids, prior


def _linear_risks(history_by_player, ids, prior, target_gameweek):
    pool = _pool_opportunity(prior)
    risks = {}
    for pid in ids:
        exposure, rate, pool_rate = _player_opportunity(history_by_player[pid], pool, target_gameweek)
        risks[pid] = exposure * (.25 + .75 * rate / max(pool_rate, EPS))
    return risks
