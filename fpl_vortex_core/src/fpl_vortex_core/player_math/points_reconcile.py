"""Reconcile analytical xPts after a central minutes-coherence repair.

Appearance points are rebuilt from the repaired appearance and 60+ masses.
Clean-sheet expectation follows 60+ eligibility. Remaining attacking, bonus,
DEFCON and concession components scale with repaired expected minutes.
"""
from math import isfinite

COMPONENT_FIELDS = (
    "appearance_points", "goal_points", "assist_points", "clean_sheet_points",
    "goals_conceded_deduction", "save_points", "penalty_save_points",
    "defcon_points", "negative_event_deductions", "bonus_points",
)
MINUTES_SCALED = (
    "goal_points", "assist_points", "goals_conceded_deduction", "save_points",
    "penalty_save_points", "defcon_points", "negative_event_deductions",
    "bonus_points", "expected_goals", "expected_assists",
    "expected_nonpenalty_goals", "expected_penalty_goals", "bonus_probability",
    "defcon_probability", "defcon_expected_contributions",
)
CS_SCALED = ("clean_sheet_points", "clean_sheet_earning_probability")


def _finite(value):
    return type(value) in (int, float) and isfinite(value)


def _scale(value, factor):
    if not _finite(value):
        return value
    return float(value) * factor


def minutes_factor(old_minutes, new_minutes):
    if not _finite(old_minutes) or not _finite(new_minutes):
        return 1.0
    if old_minutes <= 1e-12:
        return 0.0 if new_minutes <= 1e-12 else 1.0
    return max(0.0, float(new_minutes) / float(old_minutes))


def sixty_factor(old_p60, new_p60):
    if not _finite(old_p60) or not _finite(new_p60):
        return 1.0
    if old_p60 <= 1e-12:
        return 1.0 if new_p60 <= 1e-12 else 1.0
    return max(0.0, float(new_p60) / float(old_p60))


def reconcile_fixture_points(row, original):
    """Update one repaired fixture row so xPts matches repaired minutes."""
    if not row.get("decision_ready"):
        for key in ("fixture_expected_points", "analytical_xpts"):
            if key in row:
                row[key] = None
        row["xpts_reconciled"] = False
        return row
    appear = float(row["appearance_probability"])
    p60 = float(row["sixty_minute_probability"])
    new_minutes = float(row["expected_minutes"])
    old_minutes = original.get("expected_minutes")
    old_p60 = original.get("sixty_minute_probability")
    old_appear = original.get("appearance_probability")
    min_scale = minutes_factor(old_minutes, new_minutes)
    cs_scale = sixty_factor(old_p60, p60)
    changed = bool(row.get("minutes_reconciled"))
    if "appearance_points" in row or changed:
        row["appearance_points"] = appear + p60
    for key in MINUTES_SCALED:
        if key in row and _finite(row[key]):
            row[key] = _scale(row[key], min_scale)
    for key in CS_SCALED:
        if key in row and _finite(row[key]):
            row[key] = _scale(row[key], cs_scale)
    if all(key in row and _finite(row[key]) for key in COMPONENT_FIELDS):
        total = sum(float(row[key]) for key in COMPONENT_FIELDS)
    elif _finite(row.get("fixture_expected_points")):
        old_app = None
        if _finite(original.get("appearance_points")):
            old_app = float(original["appearance_points"])
        elif _finite(old_appear) and _finite(old_p60):
            old_app = float(old_appear) + float(old_p60)
        old_xpts = float(original.get("fixture_expected_points", row["fixture_expected_points"]))
        rest = old_xpts - (old_app or 0.0)
        total = (appear + p60) + rest * min_scale
    else:
        row["xpts_reconciled"] = False
        return row
    row["fixture_expected_points"] = total
    row["analytical_xpts"] = total
    row["xpts_reconciled"] = True
    row["xpts_minutes_scale"] = min_scale
    row["xpts_sixty_scale"] = cs_scale
    return row


CS_POINTS = {"GK": 4, "GKP": 4, "DEF": 4, "MID": 1, "FWD": 0}
GOAL_POINTS = {"GK": 6, "GKP": 6, "DEF": 6, "MID": 5, "FWD": 4}


def _cs_exposure(row):
    """Full-match CS for 90 minutes; partial on-pitch exposure for 60-89."""
    from math import exp
    lam = row.get("opponent_projected_goals")
    if _finite(lam) and float(lam) >= 0:
        full = exp(-float(lam))
        partial = exp(-float(lam) * (75.0 / 90.0))
        return full, partial
    team_cs = row.get("team_clean_sheet_probability", row.get("player_clean_sheet_probability"))
    if _finite(team_cs):
        full = min(1.0, max(0.0, float(team_cs)))
        return full, full
    earning = row.get("clean_sheet_earning_probability")
    p60 = row.get("sixty_minute_probability")
    if _finite(earning) and _finite(p60) and float(p60) > 1e-12:
        full = min(1.0, max(0.0, float(earning) / float(p60)))
        return full, full
    return 0.0, 0.0


def reconcile_from_minutes_bins(row, original=None):
    """Rebuild analytical xPts from the 4-bin minutes distribution."""
    from .minutes_bins import bins_from_flat, centers_for, expected_minutes_from_bins

    if not row.get("decision_ready"):
        row["xpts_reconciled"] = False
        return row
    bins = bins_from_flat(row)
    if bins is None:
        row["xpts_reconciled"] = False
        return row
    original = original or row
    appear = 1.0 - bins["0"]
    p60 = bins["60-89"] + bins["90"]
    new_minutes = expected_minutes_from_bins(bins, row)
    old_minutes = original.get("expected_minutes")
    row["appearance_probability"] = appear
    row["sixty_minute_probability"] = p60
    start = row.get("start_probability", row.get("start_any_probability"))
    if _finite(start):
        row["start_probability"] = min(appear, max(float(start), p60))
    row["expected_minutes"] = new_minutes
    row["appearance_points"] = bins["1-59"] * 1.0 + p60 * 2.0
    min_scale = minutes_factor(old_minutes, new_minutes)
    for key in MINUTES_SCALED:
        if key in original and _finite(original[key]):
            row[key] = _scale(original[key], min_scale)
        elif key in row and _finite(row[key]):
            row[key] = _scale(row[key], min_scale)
    position = row.get("position") or original.get("position") or "MID"
    cs_pts = CS_POINTS.get(position, 0)
    cs_full, cs_partial = _cs_exposure(original if original is not row else row)
    cs_hit = bins["60-89"] * cs_partial + bins["90"] * cs_full
    row["clean_sheet_earning_probability"] = cs_hit
    row["clean_sheet_points"] = cs_hit * cs_pts
    by_bin = {}
    centers = centers_for(row)
    for name, mass in bins.items():
        minutes = centers[name]
        app_pts = 0.0 if name == "0" else (1.0 if name == "1-59" else 2.0)
        scale = 0.0 if minutes <= 0 else minutes / 90.0
        attack = 0.0
        for key in ("goal_points", "assist_points", "save_points", "penalty_save_points",
                    "defcon_points", "bonus_points", "negative_event_deductions",
                    "goals_conceded_deduction"):
            base = original.get(key, row.get(key))
            old_m = original.get("expected_minutes")
            if _finite(base) and _finite(old_m) and float(old_m) > 1e-12:
                per90 = float(base) / (float(old_m) / 90.0)
                attack += per90 * scale
            elif _finite(base) and minutes > 0:
                attack += float(base) * scale
        cs = 0.0
        if name == "90":
            cs = cs_full * cs_pts
        elif name == "60-89":
            cs = cs_partial * cs_pts
        by_bin[name] = app_pts + attack + cs
    row["xpts_by_minutes_bin"] = by_bin
    bin_total = sum(bins[name] * by_bin[name] for name in bins)
    if all(key in row and _finite(row[key]) for key in COMPONENT_FIELDS):
        total = sum(float(row[key]) for key in COMPONENT_FIELDS)
    else:
        total = bin_total
    row["fixture_expected_points"] = total
    row["analytical_xpts"] = total
    row["xpts_minutes_bin_total"] = bin_total
    row["xpts_reconciled"] = True
    row["xpts_from_minutes_bins"] = True
    row["xpts_minutes_scale"] = min_scale
    from .minutes_bins import finalize_minutes_contract
    return finalize_minutes_contract(row)


def refresh_component_totals(row):
    """Publish coherent xPts and minutes-bin totals from the current components."""
    from .minutes_bins import bins_from_flat, centers_for, finalize_minutes_contract

    if not row.get("decision_ready"):
        return row
    if all(key in row and _finite(row[key]) for key in COMPONENT_FIELDS):
        total = sum(float(row[key]) for key in COMPONENT_FIELDS)
        row["fixture_expected_points"] = total
        row["analytical_xpts"] = total
    bins = bins_from_flat(row)
    if bins is None:
        return row
    position = row.get("position") or "MID"
    cs_pts = CS_POINTS.get(position, 0)
    cs_full, cs_partial = _cs_exposure(row)
    minutes_now = float(row["expected_minutes"]) if _finite(row.get("expected_minutes")) else 0.0
    by_bin = {}
    centers = centers_for(row)
    for name, mass in bins.items():
        minutes = centers[name]
        app_pts = 0.0 if name == "0" else (1.0 if name == "1-59" else 2.0)
        scale = 0.0 if minutes <= 0 or minutes_now <= 1e-12 else minutes / minutes_now
        attack = 0.0
        for key in ("goal_points", "assist_points", "save_points", "penalty_save_points",
                    "defcon_points", "bonus_points", "negative_event_deductions",
                    "goals_conceded_deduction"):
            if _finite(row.get(key)) and minutes > 0:
                attack += float(row[key]) * scale
        cs = 0.0
        if name == "90":
            cs = cs_full * cs_pts
        elif name == "60-89":
            cs = cs_partial * cs_pts
        by_bin[name] = app_pts + attack + cs
    row["xpts_by_minutes_bin"] = by_bin
    row["xpts_minutes_bin_total"] = sum(bins[name] * by_bin[name] for name in bins)
    row["xpts_reconciled"] = True
    row["xpts_from_minutes_bins"] = True
    return finalize_minutes_contract(row)


def appearance_points_consistent(row, tol=1e-9):
    if not row.get("decision_ready"):
        return row.get("analytical_xpts") is None
    if not all(_finite(row.get(k)) for k in (
            "appearance_probability", "sixty_minute_probability", "analytical_xpts")):
        return False
    expected_app = float(row["appearance_probability"]) + float(row["sixty_minute_probability"])
    if _finite(row.get("appearance_points")) and abs(float(row["appearance_points"]) - expected_app) > tol:
        return False
    if _finite(row.get("fixture_expected_points")) and abs(
            float(row["fixture_expected_points"]) - float(row["analytical_xpts"])) > tol:
        return False
    return True
