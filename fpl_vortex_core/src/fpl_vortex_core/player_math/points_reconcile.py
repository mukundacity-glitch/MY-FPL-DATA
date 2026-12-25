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
