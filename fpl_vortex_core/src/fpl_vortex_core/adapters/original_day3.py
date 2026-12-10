"""Side-effect-free Day 3 player and decision primitives (2026/27).

Ported from DAY3_source.ipynb, cells 13D/13E. These are conditional
calculations on supplied model inputs, not a substitute for the notebook's
feature extraction, fixture simulation or personalised multiweek chip plan.
"""
from itertools import combinations
from math import isfinite

SOURCE_SHA256 = "177d14c0a7058be21955552c5c9d0fc161b7e72486b2121eecb2d39f7a9b4380"
PLAYER_VERSION = "VORTEX-V2.7-PLAYER-XPTS-CUMULATIVE-DEFCON-70"
DECISION_VERSION = "VORTEX-V3.3-FPL-DECISION-ENGINE-ROLL-TRANSFER"


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not isfinite(value):
        raise ValueError("expected a finite numeric input")
    return float(value)


def minutes_distribution(appearance, sixty, mean_minutes, short_support=30.0, long_support=75.0):
    """Three-state original PMF using supplied fitted short/long supports.

    An infeasible target mean is projected onto attainable minutes exactly as
    the notebook does. Consumers must compute the PMF mean, not assert that
    it equals the target for such inputs.
    """
    app, p60, target, short, long = map(_number, (appearance, sixty, mean_minutes, short_support, long_support))
    if not (0 <= p60 <= app <= 1 and 0 <= target <= 90 and 1 <= short <= 59 and 60 <= long <= 90):
        raise ValueError("invalid probabilities, mean or minute support")
    ps = app - p60
    if p60 > 1e-12:
        long = (target - ps * short) / p60
        if not 60 <= long <= 90:
            long = max(60., min(90., long))
            if ps > 1e-12:
                short = max(1., min(59., (target - p60 * long) / ps))
    elif ps > 1e-12:
        short = max(1., min(59., target / ps))
    out = [(m, p) for m, p in ((0., 1 - app), (short, ps), (long, p60)) if p > 1e-12]
    total = sum(p for _, p in out)
    return [(m, p / total) for m, p in out]


def bonus_awards(scores, played):
    """Competition ranks of active players, not ordinal rankings of ties."""
    scores, played = list(scores), list(played)
    if len(scores) != len(played) or any(type(x) is not bool for x in played):
        raise ValueError("parallel score and played arrays required")
    active = [_number(s) for s, play in zip(scores, played) if play]
    return [max(0, 3 - sum(x > s for x in active)) if p else 0 for s, p in zip(scores, played)]


def best_lineup(squad, score_col="final_gameweek_xpts"):
    """Return XI and bench IDs in input order. No captain multiplier here.

    Only valid complete squad inputs; market legality is an upstream concern.
    Original enumeration (including strict > tie policy) is preserved.
    """
    rows = list(squad)
    ids = [r['player_id'] for r in rows]
    if len(rows) != 15 or any(type(i) is not int or i <= 0 for i in ids) or len(set(ids)) != 15:
        raise ValueError("expected 15 unique positive player IDs")
    groups = {pos: [r["player_id"] for r in rows if r['position'] == pos] for pos in ('GK', 'DEF', 'MID', 'FWD')}
    if list(map(len, groups.values())) != [2, 5, 5, 3]:
        raise ValueError("incorrect squad position quotas")
    scores = {r['player_id']: _number(r[score_col]) for r in rows}
    chosen, best = (), float('-inf')
    for gk in groups['GK']:
        for nd in range(3, 6):
            for nm in range(2, 6):
                nf = 10 - nd - nm
                if not 1 <= nf <= 3:
                    continue
                for ds in combinations(groups['DEF'], nd):
                    for ms in combinations(groups['MID'], nm):
                        for fs in combinations(groups['FWD'], nf):
                            xi = (gk,) + ds + ms + fs
                            points = sum(scores[i] for i in xi)
                            if points > best:
                                best, chosen = points, xi
    return [i for i in ids if i in chosen], [i for i in ids if i not in chosen]


def fixture_probabilities(lambda_home, lambda_away, rho):
    """Day 3 low-score correction on supplied model lambdas, not a fitted rho.

    Pure-Python marginal recurrence and four analytic score-mass transfers;
    kept independent of the archived NumPy matrix implementation.
    """
    from math import ceil, exp, fsum, sqrt
    h, a, r = map(_number, (lambda_home, lambda_away, rho))
    if not (0 < h <= 20 and 0 < a <= 20):
        raise ValueError("football goal intensities must be positive and at most 20")
    if min(1-h*a*r, 1+h*r, 1+a*r, 1-r) <= 0:
        raise ValueError("inadmissible low-score correction")
    n = max(25, ceil(max(h, a) + 12*sqrt(1 + max(h,a))))
    def marginal(lam):
        p = [exp(-lam)]
        for k in range(1, n + 1):
            p.append(p[-1]*lam/k)
        return p
    ph, pa = marginal(h), marginal(a)
    # Deltas at (0,0)/(1,1) are -d, at (0,1)/(1,0) are +d.
    d = ph[0]*pa[0]*h*a*r
    draw = fsum(x*y for x, y in zip(ph, pa)) - 2*d
    away = fsum(pa[i]*fsum(ph[:i]) for i in range(1, n+1)) + d
    total = h + a
    return {"home_win_probability": 1-draw-away, "draw_probability": draw,
            "away_win_probability": away, "both_teams_score_probability": (1-ph[0])*(1-pa[0])-d,
            "over_2_5_goals_probability": 1-exp(-total)*(1+total+total*total/2),
            "home_clean_sheet_probability": pa[0], "away_clean_sheet_probability": ph[0]}
