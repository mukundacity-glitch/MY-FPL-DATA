"""Match-relative expected bonus from BPS rank probabilities.

Bonus is a fixture contest. Expected bonus is the probability-weighted
3/2/1 award, not a deterministic ranking of mean BPS. Official tie handling
already lives in the joint BPS simulation that produces the rank
probabilities. The published award is then conserved to the official
six-point match pool.
"""
from math import isfinite

TIE_EPS = 1e-9
MATCH_BONUS_POOL = 6.0
COMPONENT_FIELDS = (
    "appearance_points", "goal_points", "assist_points", "clean_sheet_points",
    "goals_conceded_deduction", "save_points", "penalty_save_points",
    "defcon_points", "negative_event_deductions", "bonus_points",
)


def _finite(value):
    return type(value) in (int, float) and isfinite(value)


def award_bonus(scores):
    """Return {player_id: bonus} using FPL competition ranking and ties.

    ``scores`` is an iterable of (player_id, bps, appearance_weight).
    This helper remains for official ranking/tie checks. Live forecasts
    publish expected bonus from rank probabilities, not this point award.
    """
    ranked = sorted(
        ((pid, float(bps), float(weight)) for pid, bps, weight in scores
         if _finite(bps) and _finite(weight) and weight > 0),
        key=lambda row: (-row[1], row[0]))
    awards = {pid: 0.0 for pid, _, _ in ranked}
    if not ranked:
        return awards
    remaining = [3, 2, 1]
    i = 0
    while i < len(ranked) and remaining:
        j = i + 1
        while j < len(ranked) and abs(ranked[j][1] - ranked[i][1]) <= TIE_EPS:
            j += 1
        tied = ranked[i:j]
        take = min(len(tied), len(remaining))
        prize = remaining[0]
        for pid, _, weight in tied:
            awards[pid] = prize * weight
        remaining = remaining[take:]
        i = j
    return awards


def expected_bonus_from_probabilities(row):
    """True expected bonus: 1*P(1st) + 2*P(2nd) + 3*P(3rd)."""
    p1 = float(row["bonus_1_probability"]) if _finite(row.get("bonus_1_probability")) else 0.0
    p2 = float(row["bonus_2_probability"]) if _finite(row.get("bonus_2_probability")) else 0.0
    p3 = float(row["bonus_3_probability"]) if _finite(row.get("bonus_3_probability")) else 0.0
    p1, p2, p3 = max(0.0, p1), max(0.0, p2), max(0.0, p3)
    mass = p1 + p2 + p3
    if mass > 1.0 + 1e-12:
        p1, p2, p3 = p1 / mass, p2 / mass, p3 / mass
        mass = 1.0
    return dict(bonus_1_probability=p1, bonus_2_probability=p2, bonus_3_probability=p3,
                bonus_probability=mass, bonus_points=p1 + 2.0 * p2 + 3.0 * p3)


def apply_fixture_bonus(rows):
    """Publish probability-weighted expected bonus and conserve the 6-point pool."""
    by_fixture = {}
    for row in rows:
        by_fixture.setdefault(row.get("fixture_id"), []).append(row)
    diagnostics = []
    for fixture_id, group in by_fixture.items():
        prepared = []
        raw_total = 0.0
        for row in group:
            if not row.get("decision_ready"):
                continue
            if not all(_finite(row.get(k)) for k in (
                    "bonus_1_probability", "bonus_2_probability", "bonus_3_probability")):
                continue
            item = expected_bonus_from_probabilities(row)
            prepared.append((row, item))
            raw_total += item["bonus_points"]
        scale = 1.0
        if raw_total > 1e-12 and 4.0 <= raw_total <= 8.0:
            scale = MATCH_BONUS_POOL / raw_total
        awarded = 0.0
        scaled = []
        for row, item in prepared:
            p1 = item["bonus_1_probability"] * scale
            p2 = item["bonus_2_probability"] * scale
            p3 = item["bonus_3_probability"] * scale
            mass = p1 + p2 + p3
            if mass > 1.0:
                p1, p2, p3 = p1 / mass, p2 / mass, p3 / mass
                mass = 1.0
            scaled.append((row, p1, p2, p3, mass))
        for row, p1, p2, p3, mass in scaled:
            old = float(row["bonus_points"]) if _finite(row.get("bonus_points")) else 0.0
            new = p1 + 2.0 * p2 + 3.0 * p3
            row["bonus_1_probability"] = p1
            row["bonus_2_probability"] = p2
            row["bonus_3_probability"] = p3
            row["bonus_probability"] = mass
            row["bonus_points"] = new
            row["bonus_match_relative"] = True
            row["bonus_expected"] = True
            awarded += new
            if all(_finite(row.get(k)) for k in COMPONENT_FIELDS):
                total = sum(float(row[k]) for k in COMPONENT_FIELDS)
                row["fixture_expected_points"] = total
                row["analytical_xpts"] = total
            elif _finite(row.get("analytical_xpts")):
                row["analytical_xpts"] = float(row["analytical_xpts"]) - old + new
                row["fixture_expected_points"] = row["analytical_xpts"]
        diagnostics.append(dict(fixture_id=fixture_id, bonus_sum=awarded,
                                raw_expected_bonus=raw_total,
                                zero_sum_target=MATCH_BONUS_POOL, tie_scale=scale,
                                method="probability_weighted_expected_bonus"))
    return diagnostics


def base_award_sum(scores):
    awards = award_bonus(scores)
    return sum(awards.values())
