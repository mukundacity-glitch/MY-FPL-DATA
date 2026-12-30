"""Dixon-Coles low-score correlation for live FPL Data team rows.

Home/away attack-defence splits already enter the goal lambdas. This module
applies the Dixon-Coles tau adjustment on 0-0, 1-0, 0-1 and 1-1, then
rebuilds win/draw/loss and clean-sheet probabilities so they stay normalised.
"""
from math import exp, isfinite

DEFAULT_RHO = -0.08
MAX_GOALS = 10


def _finite(value):
    return type(value) in (int, float) and isfinite(value)


def rho_bounds(home, away):
    lower = max(-1.0 / home, -1.0 / away, -0.15) + 1e-9
    upper = min(1.0 / (home * away), 0.15) - 1e-9
    return lower, upper


def tau(home_goals, away_goals, lam_home, lam_away, rho):
    if home_goals == 0 and away_goals == 0:
        return 1.0 - lam_home * lam_away * rho
    if home_goals == 0 and away_goals == 1:
        return 1.0 + lam_home * rho
    if home_goals == 1 and away_goals == 0:
        return 1.0 + lam_away * rho
    if home_goals == 1 and away_goals == 1:
        return 1.0 - rho
    return 1.0


def poisson_pmf(lam, kmax=MAX_GOALS):
    masses = [exp(-lam)]
    for k in range(1, kmax + 1):
        masses.append(masses[-1] * lam / k)
    leftover = max(0.0, 1.0 - sum(masses))
    masses[-1] += leftover
    return masses


def score_matrix(lam_home, lam_away, rho=DEFAULT_RHO):
    if not (_finite(lam_home) and _finite(lam_away) and lam_home > 0 and lam_away > 0):
        raise ValueError("Dixon-Coles needs positive finite goal rates")
    low, high = rho_bounds(float(lam_home), float(lam_away))
    rho = min(high, max(low, float(rho)))
    home = poisson_pmf(float(lam_home))
    away = poisson_pmf(float(lam_away))
    matrix = []
    total = 0.0
    for i, ph in enumerate(home):
        row = []
        for j, pa in enumerate(away):
            mass = ph * pa * tau(i, j, float(lam_home), float(lam_away), rho)
            row.append(mass)
            total += mass
        matrix.append(row)
    if total <= 0:
        raise ValueError("Dixon-Coles score matrix has no mass")
    return [[mass / total for mass in row] for row in matrix], rho


def probabilities(lam_home, lam_away, rho=DEFAULT_RHO):
    matrix, rho = score_matrix(lam_home, lam_away, rho)
    home_win = draw = away_win = 0.0
    home_cs = away_cs = 0.0
    btts = 0.0
    for i, row in enumerate(matrix):
        for j, mass in enumerate(row):
            if i > j:
                home_win += mass
            elif i == j:
                draw += mass
            else:
                away_win += mass
            if j == 0:
                home_cs += mass
            if i == 0:
                away_cs += mass
            if i > 0 and j > 0:
                btts += mass
    total = home_win + draw + away_win
    return dict(
        home_win_probability=home_win / total,
        draw_probability=draw / total,
        away_win_probability=away_win / total,
        home_clean_sheet_probability=home_cs,
        away_clean_sheet_probability=away_cs,
        both_teams_score_probability=btts,
        dixon_coles_rho=rho,
        dixon_coles_applied=True,
    )


def apply_to_team_row(row, rho=DEFAULT_RHO):
    lam_home = row.get("model_lambda_home")
    lam_away = row.get("model_lambda_away")
    if not (_finite(lam_home) and _finite(lam_away) and lam_home > 0 and lam_away > 0):
        row["dixon_coles_applied"] = False
        row["dixon_coles_status"] = "unavailable_missing_lambdas"
        return row
    probs = probabilities(lam_home, lam_away, rho)
    old_home_cs = row.get("home_clean_sheet_probability")
    old_away_cs = row.get("away_clean_sheet_probability")
    row.update(probs)
    row["dixon_coles_status"] = "applied"
    row["home_attack_split"] = row.get("home_attack_strength")
    row["home_defence_split"] = row.get("home_defensive_weakness")
    row["away_attack_split"] = row.get("away_attack_strength")
    row["away_defence_split"] = row.get("away_defensive_weakness")
    row["cs_scale_home"] = (probs["home_clean_sheet_probability"] / old_home_cs
                            if _finite(old_home_cs) and old_home_cs > 1e-12 else 1.0)
    row["cs_scale_away"] = (probs["away_clean_sheet_probability"] / old_away_cs
                            if _finite(old_away_cs) and old_away_cs > 1e-12 else 1.0)
    return row


def apply_to_team_table(rows, rho=DEFAULT_RHO):
    for row in rows:
        apply_to_team_row(row, rho=rho)
    return rows


def rescale_player_clean_sheets(player_rows, team_rows):
    teams = {row["fixture_id"]: row for row in team_rows}
    for row in player_rows:
        team = teams.get(row.get("fixture_id"))
        if not team or not row.get("decision_ready"):
            continue
        home = row.get("team_id") == team.get("home_team_id")
        scale = team.get("cs_scale_home" if home else "cs_scale_away", 1.0)
        if not _finite(scale):
            continue
        for key in ("clean_sheet_points", "clean_sheet_earning_probability",
                    "player_clean_sheet_probability"):
            if _finite(row.get(key)):
                row[key] = float(row[key]) * float(scale)
        if _finite(row.get("team_clean_sheet_probability")):
            row["team_clean_sheet_probability"] = (
                team["home_clean_sheet_probability"] if home
                else team["away_clean_sheet_probability"])
        components = ("appearance_points", "goal_points", "assist_points", "clean_sheet_points",
                      "goals_conceded_deduction", "save_points", "penalty_save_points",
                      "defcon_points", "negative_event_deductions", "bonus_points")
        if all(_finite(row.get(k)) for k in components):
            total = sum(float(row[k]) for k in components)
            row["fixture_expected_points"] = total
            row["analytical_xpts"] = total
    return player_rows
