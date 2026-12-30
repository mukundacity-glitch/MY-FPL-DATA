"""Empirical-Bayes shrinkage calibration, gated until 6+ scored Gameweeks.

Structural minutes-bin centres already reduce the 60-75 minute overshoot.
Live position or minutes corrections stay off until a hold-out week exists.
"""
from math import isfinite

MIN_SCORED = 6
POSITION_PRIOR_SD = {"GK": 0.45, "DEF": 0.40, "MID": 0.35, "FWD": 0.40}


def _finite(value):
    return type(value) in (int, float) and isfinite(value)


def empirical_bayes_position(bias_by_week, *, prior_mean=0.0, prior_sd=0.4):
    values = [float(v) for v in bias_by_week if _finite(v)]
    n = len(values)
    if n == 0:
        return dict(n=0, raw=None, shrunk=None, weight=0.0)
    raw = sum(values) / n
    sample_sd = (sum((v - raw) ** 2 for v in values) / n) ** 0.5 if n > 1 else prior_sd
    weight = n / (n + (sample_sd ** 2) / max(prior_sd ** 2, 1e-9))
    shrunk = weight * raw + (1.0 - weight) * prior_mean
    return dict(n=n, raw=raw, shrunk=shrunk, weight=weight)


def structural_minutes_centres():
    """60-89 centres below 75 minutes, matching earlier substitutions."""
    return {"GK": 82.0, "GKP": 82.0, "DEF": 78.0, "MID": 72.0, "FWD": 70.0}


def calibration_plan(ledger):
    weeks = {k: v for k, v in (ledger or {}).items() if k != "calibration"}
    ready = len(weeks) >= MIN_SCORED
    positions = {}
    for pos in ("GK", "DEF", "MID", "FWD"):
        series = []
        for row in weeks.values():
            bias = (row.get("position_bias") or {}).get(pos)
            if _finite(bias):
                series.append(bias)
        positions[pos] = empirical_bayes_position(
            series, prior_sd=POSITION_PRIOR_SD[pos])
    minutes_gap = []
    for row in weeks.values():
        bucket = (row.get("minute_buckets") or {}).get("60-75") or {}
        if _finite(bucket.get("predicted")) and _finite(bucket.get("actual")):
            minutes_gap.append(float(bucket["predicted"]) - float(bucket["actual"]))
    return dict(
        scored_count=len(weeks),
        minimum_required=MIN_SCORED,
        ready=ready,
        apply_corrections=False,
        holdout_policy="fit_on_earlier_weeks_score_on_later_unseen_week",
        position_empirical_bayes=positions,
        minutes_60_75_overshoot=None if not minutes_gap else sum(minutes_gap) / len(minutes_gap),
        structural_centres=structural_minutes_centres(),
        reason=("Need 6+ scored Gameweeks and a hold-out week before any live correction."
                if not ready else
                "Enough weeks exist to trial empirical-Bayes shrinkage on a hold-out week; do not apply automatically."),
    )
