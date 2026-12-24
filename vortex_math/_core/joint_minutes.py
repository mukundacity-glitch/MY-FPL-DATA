"""Research-only single-fixture joint minutes/start distribution.

The observed minutes and starting flag are paired states; a single tilted PMF
reconciles the canonical unconditional xMins. No second availability adjustment.
The existing bank/forecast path is deliberately not changed.
"""
from collections import Counter, defaultdict
from math import exp, fsum, isclose, isfinite, log
from types import MappingProxyType

# Fixed from the existing selected start-probability research, not GW16 tuning.
PRIOR_WEIGHT = .5
HALF_LIFE = 1.5
TOLERANCE = 1e-8


def _joint_weights(history_by_player, target_gameweek):
    if type(target_gameweek) is not int or not 2 <= target_gameweek <= 38 or not history_by_player:
        raise ValueError('Invalid target/cohort')
    pool = Counter()
    groups = {}
    for pid, rows in history_by_player.items():
        if type(pid) is not int or pid <= 0 or not rows:
            raise ValueError('Invalid player/history')
        previous = 0
        group = []
        for gw, row in rows:
            if type(gw) is not int or not previous < gw < target_gameweek:
                raise ValueError('Future, duplicate or unordered minute history')
            previous = gw
            minute, start = row['minutes'], row['starts']
            if type(minute) is not int or not 0 <= minute <= 90 or type(start) is not int or start not in (0, 1) or (start and minute == 0):
                raise ValueError('Unattributed or inconsistent single-fixture minute/start evidence')
            pair = (minute, start)
            pool[pair] += 1
            group.append((gw, pair))
        if not any(pair[0] > 0 for _, pair in group):
            raise ValueError('Cold-start player requires separate validated evidence')
        groups[pid] = group
    total = sum(pool.values())
    prior = {pair: PRIOR_WEIGHT*n/total for pair,n in pool.items()}
    result = {}
    for pid, rows in groups.items():
        weights = defaultdict(float, prior)
        for gw, pair in rows:
            weights[pair] += 2 ** (-(target_gameweek - 1 - gw)/HALF_LIFE)
        result[pid] = dict(sorted(weights.items()))
    return result


def _condition_minutes(weights, expected_minutes):
    if type(expected_minutes) not in (int,float) or not isfinite(expected_minutes) or not 0 <= expected_minutes <= 90:
        raise ValueError('Invalid canonical unconditional xMins')
    lo, hi = min(p[0] for p in weights), max(p[0] for p in weights)
    if not lo-TOLERANCE <= expected_minutes <= hi+TOLERANCE:
        raise ValueError('Canonical mean is outside observed minute support')
    if isclose(expected_minutes,lo,abs_tol=TOLERANCE,rel_tol=0) or isclose(expected_minutes,hi,abs_tol=TOLERANCE,rel_tol=0):
        level=lo if isclose(expected_minutes,lo,abs_tol=TOLERANCE,rel_tol=0) else hi
        mass={p:w for p,w in weights.items() if p[0]==level};den=fsum(mass.values());return {p:w/den for p,w in mass.items()}
    def tilt(v):
        logits={p:log(w)+v*p[0] for p,w in weights.items()}
        maximum=max(logits.values());mass={p:exp(z-maximum) for p,z in logits.items()};total=fsum(mass.values())
        return {p:w/total for p,w in mass.items()}
    def mean(v):return fsum(p[0]*q for p,q in tilt(v).items())
    a,b=-.1,.1
    for _ in range(48):
        if mean(a)<=expected_minutes<=mean(b):break
        a*=2;b*=2
    else:raise ValueError('Canonical xMins could not be bracketed')
    for _ in range(64):
        mid=(a+b)/2
        if mean(mid)<expected_minutes:a=mid
        else:b=mid
    return tilt((a+b)/2)


def candidate_joint_minutes_distributions(history_by_player, expected_minutes, target_gameweek, *, single_fixture_round):
    """Opt-in research PMF; caller must verify complete single-fixture cohort and point-in-time history.

    Exact expected minute equality and event coherence follow from the PMF.
    Unknown/unsupported and DGW inputs raise rather than infer a probability.
    """
    if single_fixture_round is not True or set(history_by_player)!=set(expected_minutes):
        raise ValueError('Single-fixture cohort and canonical xMins must match')
    weighted=_joint_weights(history_by_player,target_gameweek);out={}
    for pid, weights in weighted.items():
        pmf=_condition_minutes(weights,expected_minutes[pid])
        x=fsum(p[0]*v for p,v in pmf.items());appearance=fsum(v for (m,_),v in pmf.items() if m>0);start=fsum(v for (_,s),v in pmf.items() if s);sixty=fsum(v for (m,_),v in pmf.items() if m>=60)
        if not isclose(fsum(pmf.values()),1,abs_tol=1e-10,rel_tol=0) or not isclose(x,expected_minutes[pid],abs_tol=TOLERANCE,rel_tol=0) or not 0<=start<=appearance+TOLERANCE or not 0<=sixty<=appearance+TOLERANCE:
            raise ValueError('Joint-minute probability contract failed')
        out[pid]=MappingProxyType(dict(pmf=MappingProxyType(pmf),xmins=x,appearance_probability=appearance,starting_probability=start,sixty_probability=sixty,scope='research_only_single_fixture'))
    return MappingProxyType(out)
