"""Match-relative BPS bonus awards with official FPL tie handling.

Bonus is a fixture contest, not an independent player average. Expected BPS
scores are ranked among participating players and 3/2/1 points are awarded
with standard tie rules. The base (no-tie) award sums to 6 per fixture.
"""
from math import isfinite

TIE_EPS = 1e-9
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
    """
    ranked = sorted(
        ((pid, float(bps), float(weight)) for pid, bps, weight in scores
         if _finite(bps) and _finite(weight) and weight > 0),
        key=lambda row: (-row[1], row[0]))
    awards = {pid: 0.0 for pid, _, _ in ranked}
    if not ranked:
        return awards
    # Competition ranking: ties share the highest remaining award and skip.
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


def apply_fixture_bonus(rows):
    """Replace independent bonus averages with match-relative awards."""
    by_fixture = {}
    for row in rows:
        by_fixture.setdefault(row.get("fixture_id"), []).append(row)
    diagnostics = []
    for fixture_id, group in by_fixture.items():
        scores = []
        for row in group:
            if not row.get("decision_ready"):
                continue
            bps = row.get("bps_expected_score")
            appear = row.get("appearance_probability")
            if _finite(bps) and _finite(appear):
                scores.append((row["player_id"], float(bps), float(appear)))
        awards = award_bonus(scores)
        raw_total = sum(awards.values())
        scale = 1.0
        if raw_total > 1e-12:
            # Keep the contest zero-sum around the official 6-point pool,
            # allowing tie inflation before a light renormalisation.
            target = 6.0
            scale = target / raw_total if raw_total > target + 0.75 else 1.0
        awarded = 0.0
        for row in group:
            if row.get("player_id") not in awards:
                continue
            old = float(row["bonus_points"]) if _finite(row.get("bonus_points")) else 0.0
            new = awards[row["player_id"]] * scale
            row["bonus_points"] = new
            row["bonus_probability"] = min(1.0, new / 3.0) if new > 0 else 0.0
            row["bonus_match_relative"] = True
            awarded += new
            if all(_finite(row.get(k)) for k in COMPONENT_FIELDS):
                total = sum(float(row[k]) for k in COMPONENT_FIELDS)
                row["fixture_expected_points"] = total
                row["analytical_xpts"] = total
            elif _finite(row.get("analytical_xpts")):
                row["analytical_xpts"] = float(row["analytical_xpts"]) - old + new
                row["fixture_expected_points"] = row["analytical_xpts"]
        diagnostics.append(dict(fixture_id=fixture_id, bonus_sum=awarded,
                                zero_sum_target=6.0, tie_scale=scale))
    return diagnostics


def base_award_sum(scores):
    awards = award_bonus(scores)
    return sum(awards.values())
