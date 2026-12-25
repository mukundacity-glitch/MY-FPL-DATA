"""Central minutes-event coherence for published FPL Data rows.

Historical start and 60+ rates are fitted separately, so a substitute who
later plays 60+ minutes can produce p(60+) > p(start). Short-rest multipliers
are also applied independently. Expected minutes can sit outside the support
implied by appearance and 60+ probabilities.

Every published row is projected onto:

    0 <= p(60+) <= p(start) <= p(appear) <= 1

and expected minutes inside the coherent support. Non-finite inputs are not
repaired; they are marked incoherent and blocked from decision-ready output.
"""
from math import isfinite

EPS = 1e-12
SHORT_MIN = 1.0
SHORT_MAX = 59.0
LONG_MIN = 60.0
LONG_MAX = 90.0


def _finite_prob(value):
    return type(value) in (int, float) and isfinite(value)


def minutes_support(p_appear, p60):
    """Return (low, high) expected-minutes bounds for coherent event masses."""
    p_short = max(0.0, p_appear - p60)
    low = p60 * LONG_MIN + p_short * SHORT_MIN
    high = p60 * LONG_MAX + p_short * SHORT_MAX
    high = min(high, LONG_MAX * p_appear)
    if p_appear <= EPS:
        return 0.0, 0.0
    return low, high


def ordering_ok(p_appear, p_start, p60):
    return (0.0 - EPS <= p60 <= p_start + EPS <= p_appear + EPS <= 1.0 + EPS
            and p_start <= 1.0 + EPS)


def minutes_ok(p_appear, p60, expected_minutes):
    if not _finite_prob(expected_minutes):
        return False
    low, high = minutes_support(p_appear, p60)
    return low - 1e-8 <= expected_minutes <= high + 1e-8


def coherent_row(p_appear, p_start, p60, expected_minutes):
    """Project one fixture row onto the coherent minutes set.

    Returns a dict with repaired values, whether a repair occurred, and
    whether the row is decision-ready.
    """
    original = dict(appearance_probability=p_appear, start_probability=p_start,
                    sixty_minute_probability=p60, expected_minutes=expected_minutes)
    if not all(_finite_prob(v) for v in original.values()):
        return dict(original, minutes_coherent=False, minutes_reconciled=False,
                    decision_ready=False, incoherent_reason="nonfinite_minutes_fields")
    appear = min(1.0, max(0.0, float(p_appear)))
    start = min(1.0, max(0.0, float(p_start)))
    sixty = min(1.0, max(0.0, float(p60)))
    minutes = min(90.0, max(0.0, float(expected_minutes)))
    # A 60+ appearance is treated as start-equivalent for the published
    # contract: FPL 60+ mass cannot exceed start mass. Appearance covers both.
    appear = max(appear, start, sixty)
    start = min(appear, max(start, sixty))
    sixty = min(sixty, start)
    low, high = minutes_support(appear, sixty)
    repaired_minutes = min(max(minutes, low), high)
    reconciled = (abs(appear - float(p_appear)) > 1e-12
                  or abs(start - float(p_start)) > 1e-12
                  or abs(sixty - float(p60)) > 1e-12
                  or abs(repaired_minutes - float(expected_minutes)) > 1e-8)
    ready = ordering_ok(appear, start, sixty) and minutes_ok(appear, sixty, repaired_minutes)
    return dict(appearance_probability=appear, start_probability=start,
                sixty_minute_probability=sixty, expected_minutes=repaired_minutes,
                minutes_coherent=ready, minutes_reconciled=reconciled,
                decision_ready=ready,
                incoherent_reason=None if ready else "minutes_projection_failed")


def apply_to_fixture_row(row):
    """Repair one published player-fixture mapping in place and return it."""
    from .points_reconcile import reconcile_fixture_points

    original = {key: row.get(key) for key in (
        "appearance_probability", "start_probability", "sixty_minute_probability",
        "expected_minutes", "appearance_points", "fixture_expected_points",
        "analytical_xpts")}
    result = coherent_row(row.get("appearance_probability"), row.get("start_probability"),
                          row.get("sixty_minute_probability"), row.get("expected_minutes"))
    row["appearance_probability"] = result["appearance_probability"]
    row["start_probability"] = result["start_probability"]
    row["sixty_minute_probability"] = result["sixty_minute_probability"]
    row["expected_minutes"] = result["expected_minutes"]
    row["minutes_coherent"] = result["minutes_coherent"]
    row["minutes_reconciled"] = result["minutes_reconciled"]
    row["decision_ready"] = result["decision_ready"]
    row["incoherent_reason"] = result["incoherent_reason"]
    if not result["decision_ready"]:
        row["appearance_probability"] = None
        row["start_probability"] = None
        row["sixty_minute_probability"] = None
        row["expected_minutes"] = None
    if result["minutes_reconciled"] or not result["decision_ready"]:
        reconcile_fixture_points(row, original)
    elif row.get("decision_ready") and "appearance_probability" in row:
        # Keep appearance points aligned even when no numeric repair was required.
        if "appearance_points" in row:
            row["appearance_points"] = (float(row["appearance_probability"])
                                        + float(row["sixty_minute_probability"]))
    return row


def require_decision_ready(row):
    """Raise if a row is not safe for decision-ready consumption."""
    if not row.get("decision_ready"):
        raise ValueError("Incoherent minutes row blocked from decision-ready output")
    if not ordering_ok(row["appearance_probability"], row["start_probability"],
                       row["sixty_minute_probability"]):
        raise ValueError("Minutes probability ordering")
    if not minutes_ok(row["appearance_probability"], row["sixty_minute_probability"],
                      row["expected_minutes"]):
        raise ValueError("Expected minutes outside coherent support")
    return row
