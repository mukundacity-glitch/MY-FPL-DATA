"""Model-implied FPL outcome distributions from one coherent forecast row.

This is not a second predictive model and it is not fitted on the two scored
Gameweeks currently in the accuracy ledger. It converts the published
minutes events, attacking rates, clean-sheet, DEFCON and bonus fields into a
discrete points distribution that downstream solvers can use for autosub,
Bench Boost, hit risk and rank-climbing scenarios.
"""
from collections import defaultdict
from math import exp, isfinite

GOAL_POINTS = {"GK": 6, "GKP": 6, "DEF": 6, "MID": 5, "FWD": 4}
CLEAN_SHEET_POINTS = {"GK": 4, "GKP": 4, "DEF": 4, "MID": 1, "FWD": 0}
QUANTILES = (0.10, 0.25, 0.50, 0.75, 0.90)


def _finite(value, default=0.0):
    if type(value) in (int, float) and isfinite(value):
        return float(value)
    return default


def poisson_pmf(lam, kmax):
    lam = max(0.0, float(lam))
    masses = []
    term = exp(-lam) if lam < 700 else 0.0
    masses.append(term)
    for k in range(1, kmax + 1):
        term *= lam / k
        masses.append(term)
    total = sum(masses)
    if total <= 0:
        return [1.0] + [0.0] * kmax
    leftover = max(0.0, 1.0 - total)
    masses[-1] += leftover
    return masses


def _convolve(left, right):
    out = defaultdict(float)
    for a, pa in left.items():
        for b, pb in right.items():
            out[a + b] += pa * pb
    return dict(out)


def _scale_attack(expected, minutes, full=90.0):
    if minutes <= 0 or expected <= 0:
        return 0.0
    return expected * (minutes / full)


def _scale_to_state(expected, minutes, expected_minutes):
    if minutes <= 0 or expected == 0:
        return 0.0
    if expected_minutes <= 1e-12:
        return expected * (minutes / 90.0)
    return expected * (minutes / expected_minutes)


def fixture_pmf(row):
    """Return {points: probability} for one coherent player-fixture row."""
    if row.get("decision_ready") is False or row.get("coverage") == "pending":
        return None
    appear = row.get("appearance_probability")
    p60 = row.get("sixty_minute_probability")
    minutes = row.get("expected_minutes")
    if any(v is None for v in (appear, p60, minutes)):
        return None
    position = row.get("position") or "MID"
    if position == "GKP":
        position = "GK"
    bins = row.get("minutes_bins") if isinstance(row.get("minutes_bins"), dict) else None
    if bins and all(k in bins for k in ("0", "1-59", "60-89", "90")):
        p_dnp = max(0.0, float(bins["0"]))
        p_short = max(0.0, float(bins["1-59"]))
        p_6089 = max(0.0, float(bins["60-89"]))
        p_90 = max(0.0, float(bins["90"]))
        mass = p_dnp + p_short + p_6089 + p_90
        if mass <= 0:
            return {0: 1.0}
        p_dnp, p_short, p_6089, p_90 = p_dnp / mass, p_short / mass, p_6089 / mass, p_90 / mass
        from .minutes_bins import centers_for
        centers = centers_for(row)
        short_minutes, mid_minutes, full_minutes = centers["1-59"], centers["60-89"], centers["90"]
        states = ((0.0, p_dnp, 0.0, 0.0),
                  (short_minutes, p_short, 1.0, 0.0),
                  (mid_minutes, p_6089, 2.0, 0.75),
                  (full_minutes, p_90, 2.0, 1.0))
    else:
        p_dnp = max(0.0, 1.0 - appear)
        p_short = max(0.0, appear - p60)
        p_long = max(0.0, p60)
        mass = p_dnp + p_short + p_long
        if mass <= 0:
            return {0: 1.0}
        p_dnp, p_short, p_long = p_dnp / mass, p_short / mass, p_long / mass
        short_minutes = 30.0 if p_short <= 0 else min(59.0, max(1.0, (minutes - p_long * 75.0) / p_short if p_short else 30.0))
        long_minutes = 75.0 if p_long <= 0 else min(90.0, max(60.0, (minutes - p_short * short_minutes) / p_long if p_long else 75.0))
        states = ((0.0, p_dnp, 0.0, 0.0),
                  (short_minutes, p_short, 1.0, 0.0),
                  (long_minutes, p_long, 2.0, 1.0))
    xg = _finite(row.get("expected_goals"))
    xa = _finite(row.get("expected_assists"))
    defcon = min(1.0, max(0.0, _finite(row.get("defcon_probability"))))
    bonus = [_finite(row.get("bonus_1_probability")),
             _finite(row.get("bonus_2_probability")),
             _finite(row.get("bonus_3_probability"))]
    bonus_mass = min(1.0, sum(bonus))
    pmf = defaultdict(float)
    goal_pts = GOAL_POINTS.get(position, 4)
    cs_pts = CLEAN_SHEET_POINTS.get(position, 0)
    opp_lam = _finite(row.get("opponent_projected_goals"))
    save_pts = _finite(row.get("save_points"))
    pen_save_pts = _finite(row.get("penalty_save_points"))
    negative = _finite(row.get("negative_event_deductions"))
    minutes_now = max(_finite(row.get("expected_minutes")), 1e-9)
    for mins, p_state, appearance_pts, long_flag in states:
        if p_state <= 0:
            continue
        goals = poisson_pmf(_scale_to_state(xg, mins, minutes_now), 5)
        assists = poisson_pmf(_scale_to_state(xa, mins, minutes_now), 4)
        if opp_lam > 0 and mins >= 60.0:
            cs_hit = exp(-opp_lam * (mins / 90.0))
        elif mins >= 60.0:
            cs = min(1.0, max(0.0, _finite(row.get("clean_sheet_earning_probability",
                                                   row.get("player_clean_sheet_probability")))))
            cs_hit = cs
        else:
            cs_hit = 0.0
        conceded = (poisson_pmf(opp_lam * mins / 90.0, 8)
                    if position in ("GK", "DEF") and mins > 0 and opp_lam > 0 else [1.0])
        extra = _scale_to_state(save_pts + pen_save_pts + negative, mins, minutes_now)
        extra_base = int(extra) if extra >= 0 else -int(-extra)
        extra_frac = extra - extra_base
        bonus_states = [(0, max(0.0, 1.0 - bonus_mass) if mins > 0 else 1.0)]
        if mins > 0:
            bonus_states.extend((award, pb) for award, pb in enumerate(bonus, 1) if pb > 0)
        extra_states = [(extra_base, 1.0 - abs(extra_frac))]
        if abs(extra_frac) > 1e-12:
            extra_states.append((extra_base + (-1 if extra_frac < 0 else 1), abs(extra_frac)))
        for g, pg in enumerate(goals):
            for a, pa in enumerate(assists):
                attack = p_state * pg * pa
                dc_hit = defcon if mins > 0 else 0.0
                for cs_on, pcs in ((0, 1.0 - cs_hit), (cs_pts, cs_hit)):
                    if pcs <= 0:
                        continue
                    for dc_on, pdc in ((0, 1.0 - dc_hit), (2, dc_hit)):
                        if pdc <= 0:
                            continue
                        for conceded_goals, pc in enumerate(conceded):
                            if pc <= 0:
                                continue
                            gc_pts = -(conceded_goals // 2) if position in ("GK", "DEF") else 0
                            base = appearance_pts + g * goal_pts + a * 3 + cs_on + dc_on + gc_pts
                            for extra_pts, pe in extra_states:
                                if pe <= 0:
                                    continue
                                for award, pb in bonus_states:
                                    if pb <= 0:
                                        continue
                                    pmf[int(base + extra_pts + award)] += (
                                        attack * pcs * pdc * pc * pe * pb)
    total = sum(pmf.values())
    if total <= 0:
        return {0: 1.0}
    return {k: v / total for k, v in sorted(pmf.items())}


def summarize_pmf(pmf):
    if not pmf:
        return None
    items = sorted(pmf.items())
    mean = sum(points * prob for points, prob in items)
    second = sum((points ** 2) * prob for points, prob in items)
    variance = max(0.0, second - mean ** 2)
    cdf = 0.0
    quantiles = {}
    targets = list(QUANTILES)
    qi = 0
    for points, prob in items:
        cdf += prob
        while qi < len(targets) and cdf + 1e-15 >= targets[qi]:
            quantiles[f"p{int(targets[qi] * 100)}"] = points
            qi += 1
    while qi < len(targets):
        quantiles[f"p{int(targets[qi] * 100)}"] = items[-1][0]
        qi += 1
    p10 = sum(prob for points, prob in items if points >= 10)
    p15 = sum(prob for points, prob in items if points >= 15)
    return dict(mean=mean, variance=variance, std=variance ** 0.5,
                p10_points=quantiles["p10"], p25_points=quantiles["p25"],
                p50_points=quantiles["p50"], p75_points=quantiles["p75"],
                p90_points=quantiles["p90"], p_10plus=p10, p_15plus=p15,
                pmf={str(k): v for k, v in items})


def gameweek_distribution(fixture_rows):
    """Convolve fixture distributions for one player-gameweek."""
    combined = {0: 1.0}
    used = 0
    for row in fixture_rows:
        pmf = fixture_pmf(row)
        if pmf is None:
            return None
        combined = _convolve(combined, pmf)
        used += 1
    if used == 0:
        return summarize_pmf({0: 1.0})
    return summarize_pmf(combined)


def attach_fixture_distribution(row):
    summary = summarize_pmf(fixture_pmf(row))
    if summary is None:
        for key in ("points_mean", "points_variance", "points_std", "p10_points",
                    "p25_points", "p50_points", "p75_points", "p90_points",
                    "p_10plus", "p_15plus"):
            row[key] = None
        row["distribution_status"] = "unavailable"
        return row
    row["points_mean"] = summary["mean"]
    row["points_variance"] = summary["variance"]
    row["points_std"] = summary["std"]
    row["p10_points"] = summary["p10_points"]
    row["p25_points"] = summary["p25_points"]
    row["p50_points"] = summary["p50_points"]
    row["p75_points"] = summary["p75_points"]
    row["p90_points"] = summary["p90_points"]
    row["p_10plus"] = summary["p_10plus"]
    row["p_15plus"] = summary["p_15plus"]
    row["distribution_status"] = "model_implied_uncalibrated"
    return row
