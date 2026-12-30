"""Reallocate team xG and xA from per-90 rates, minutes and set-piece roles.

Assist share follows shrunk xA/90 and expected minutes. Historical FPL-assist
conversion is retained only as a mild, heavily shrunk nudge so a high-xA
creator cannot lose most of the assist pool to a teammate with a noisier
conversion spike. Penalty xG stays on official penalty order.
"""
from math import isfinite

GOAL_POINTS = {"GK": 6, "GKP": 6, "DEF": 6, "MID": 5, "FWD": 4}
ASSIST_POINTS = 3.0
CONVERSION_PRIOR_STRENGTH = 4.0
CONVERSION_FLOOR = 0.80
CONVERSION_CEILING = 1.20
SET_PIECE_ASSIST_BOOST = {1: 1.10, 2: 1.05, 3: 1.02}


def _finite(value):
    return type(value) in (int, float) and isfinite(value)


def _num(value, default=0.0):
    return float(value) if _finite(value) else default


def official_availability(row):
    fixture_avail = row.get("availability_probability")
    if _finite(fixture_avail):
        return min(1.0, max(0.0, float(fixture_avail)))
    chance = row.get("chance_of_playing_next_round")
    if _finite(chance):
        value = float(chance)
        if value > 1.0:
            value = value / 100.0
        return min(1.0, max(0.0, value))
    status = str(row.get("status") or "a").lower().strip()
    return {"a": 1.0, "d": 0.75, "i": 0.0, "s": 0.0, "u": 0.0, "n": 0.0}.get(status, 0.75)


def conversion_factor(row):
    """Mild empirical-Bayes conversion around 1.0, then a narrow clip."""
    raw = _num(row.get("fpl_assist_per_xa"), 1.0)
    reliability = min(1.0, max(0.0, _num(row.get("assist_conversion_reliability"), 0.0)))
    weight = reliability / (reliability + CONVERSION_PRIOR_STRENGTH)
    shrunk = 1.0 + weight * (raw - 1.0)
    return min(CONVERSION_CEILING, max(CONVERSION_FLOOR, shrunk))


def set_piece_assist_boost(row):
    order = row.get("corner_fk_order")
    if not _finite(order):
        order = row.get("direct_freekick_order")
    if not _finite(order):
        return 1.0
    return SET_PIECE_ASSIST_BOOST.get(int(order), 1.0)


def _minutes(row):
    if _finite(row.get("expected_minutes")):
        return min(90.0, max(0.0, float(row["expected_minutes"])))
    return 0.0


def goal_weight(row):
    return max(0.0, _num(row.get("npxg_per90"))) * _minutes(row) / 90.0


def assist_weight(row):
    # Share follows per-90 creation and minutes. Conversion stays a mild
    # diagnostic; team assistability already maps xA into FPL assists.
    return (max(0.0, _num(row.get("xa_per90"))) * _minutes(row) / 90.0
            * set_piece_assist_boost(row))


def _penalty_share(row, team_rows):
    eligible = [item for item in team_rows if _minutes(item) > 1e-9]
    raw = max(0.0, _num(row.get("penalty_taker_probability"))) if _minutes(row) > 1e-9 else 0.0
    total = sum(max(0.0, _num(item.get("penalty_taker_probability")))
                for item in eligible)
    if total > 1e-12:
        return raw / total
    ordered = [item for item in eligible if _finite(item.get("penalty_order"))]
    if ordered:
        best = min(ordered, key=lambda item: int(item["penalty_order"]))
        return 1.0 if best is row or best.get("player_id") == row.get("player_id") else 0.0
    return 0.0


def reallocate_team_attack(player_rows, team_rows=None):
    """Rewrite goal/assist shares and expected returns from current lambdas."""
    teams = {}
    if team_rows:
        teams = {row["fixture_id"]: row for row in team_rows}
    grouped = {}
    for row in player_rows:
        grouped.setdefault((row.get("fixture_id"), row.get("team_id")), []).append(row)
    diagnostics = []
    for (fixture_id, team_id), group in grouped.items():
        team = teams.get(fixture_id) or {}
        sample = group[0]
        home = sample.get("team_id") == team.get("home_team_id") if team else sample.get("venue") == "H"
        lam = None
        np_lam = None
        pen_lam = None
        if team:
            lam = team.get("model_lambda_home" if home else "model_lambda_away")
            np_lam = team.get("model_lambda_home_nonpenalty" if home else "model_lambda_away_nonpenalty")
            pen_lam = team.get("model_lambda_home_penalty" if home else "model_lambda_away_penalty")
        if not _finite(lam):
            lam = sample.get("team_projected_goals")
        if not _finite(np_lam):
            np_lam = sample.get("team_nonpenalty_projected_goals")
        if not _finite(pen_lam):
            pen_lam = sample.get("team_penalty_projected_goals")
        if not _finite(lam) or float(lam) <= 0:
            continue
        lam = float(lam)
        np_lam = float(np_lam) if _finite(np_lam) else lam
        pen_lam = float(pen_lam) if _finite(pen_lam) else max(0.0, lam - np_lam)
        assist_rate = sample.get("team_assistability_rate", sample.get("fpl_assist_per_goal_rate"))
        if not _finite(assist_rate):
            assist_rate = 0.92
        assist_rate = min(1.0, max(0.0, float(assist_rate)))
        g_weights = [goal_weight(row) for row in group]
        a_weights = [assist_weight(row) for row in group]
        g_total = sum(g_weights)
        a_total = sum(a_weights)
        allocated_goals = 0.0
        allocated_assists = 0.0
        for row, g_w, a_w in zip(group, g_weights, a_weights):
            if not row.get("decision_ready") and _minutes(row) <= 0:
                row["goal_share"] = 0.0
                row["assist_share"] = 0.0
                row["expected_nonpenalty_goals"] = 0.0
                row["expected_penalty_goals"] = 0.0
                row["expected_goals"] = 0.0
                row["expected_assists"] = 0.0
                row["goal_points"] = 0.0
                row["assist_points"] = 0.0
                continue
            np_share = (g_w / g_total) if g_total > 1e-12 else 0.0
            pen_share = _penalty_share(row, group)
            ast_share = (a_w / a_total) if a_total > 1e-12 else 0.0
            mu_np = np_lam * np_share
            mu_pen = pen_lam * pen_share
            mu_goal = mu_np + mu_pen
            mu_assist = lam * assist_rate * ast_share
            old_goals = _num(row.get("expected_goals"))
            old_assists = _num(row.get("expected_assists"))
            row["expected_nonpenalty_goals"] = mu_np
            row["expected_penalty_goals"] = mu_pen
            row["expected_goals"] = mu_goal
            row["expected_assists"] = mu_assist
            row["goal_share"] = mu_goal / lam if lam > 0 else 0.0
            row["assist_share"] = ast_share
            row["goal_allocation_ready"] = g_total > 1e-12
            row["assist_allocation_ready"] = a_total > 1e-12
            position = row.get("position") or "MID"
            row["goal_points"] = mu_goal * GOAL_POINTS.get(position, 4)
            row["assist_points"] = mu_assist * ASSIST_POINTS
            row["team_projected_goals"] = lam
            row["team_nonpenalty_projected_goals"] = np_lam
            row["team_penalty_projected_goals"] = pen_lam
            row["attack_allocation_model"] = "per90_minutes_eb_conversion_set_piece"
            allocated_goals += mu_goal
            allocated_assists += mu_assist
            if _finite(row.get("analytical_xpts")):
                delta = ((mu_goal - old_goals) * GOAL_POINTS.get(position, 4)
                         + (mu_assist - old_assists) * ASSIST_POINTS)
                # Component rebuild happens later; keep a diagnostic delta only.
                row["attack_allocation_xpts_delta"] = delta
        diagnostics.append(dict(
            fixture_id=fixture_id, team_id=team_id, team_lambda=lam,
            allocated_goals=allocated_goals, allocated_assists=allocated_assists,
            goal_weight_sum=g_total, assist_weight_sum=a_total))
    return diagnostics
