"""Adjust team goal lambdas for official player availability.

Missing attackers reduce a team's scoring rate by the unavailable share of
xG+xA above a replacement-level starter. Missing defenders and goalkeepers
raise the opponent's scoring rate. The adjustment uses official status and
chance of playing, never named players or clubs.
"""
from math import exp, isfinite

from ..adapters.day3_team_odds import project as odds_projection
from ..player_math.attack_allocation import official_availability

ATTACK_REPLACEMENT = {"GK": 0.85, "GKP": 0.85, "DEF": 0.70, "MID": 0.55, "FWD": 0.50}
DEFENCE_WEIGHT = {"GK": 1.00, "GKP": 1.00, "DEF": 0.72, "MID": 0.22, "FWD": 0.08}
ATTACK_FLOOR = 0.72
ATTACK_CEILING = 1.00
DEFENCE_FLOOR = 1.00
DEFENCE_CEILING = 1.28
MIN_LAMBDA = 0.20
MAX_LAMBDA = 4.50


def _finite(value):
    return type(value) in (int, float) and isfinite(value)


def _num(value, default=0.0):
    return float(value) if _finite(value) else default


def typical_minutes(player, fixture_row=None):
    starts = _num(player.get("starts"), 0.0)
    minutes = _num(player.get("minutes"), 0.0)
    if starts > 0:
        return min(90.0, max(0.0, minutes / starts))
    if minutes > 0:
        return min(90.0, minutes / 8.0)
    if fixture_row and _finite(fixture_row.get("expected_minutes")):
        source = dict(player or {})
        if fixture_row:
            source.update({k: fixture_row[k] for k in fixture_row if fixture_row[k] is not None})
        avail = official_availability(source if source else player)
        raw = float(fixture_row["expected_minutes"])
        if avail > 1e-9:
            return min(90.0, raw / avail)
        return min(90.0, raw)
    return 0.0


def attacking_weight(player, fixture_row=None):
    row = fixture_row or {}
    npxg = _num(row.get("npxg_per90"), _num(player.get("npxg_per90")))
    xa = _num(row.get("xa_per90"), _num(player.get("xa_per90")))
    return max(0.0, npxg + xa) * typical_minutes(player, fixture_row) / 90.0


def defensive_weight(player, fixture_row=None):
    position = (fixture_row or player).get("position") or player.get("position") or "MID"
    return DEFENCE_WEIGHT.get(position, 0.22) * typical_minutes(player, fixture_row) / 90.0


def team_availability_multipliers(players, fixture_by_id=None):
    fixture_by_id = fixture_by_id or {}
    attack_full = attack_eff = 0.0
    defence_full = defence_eff = 0.0
    missing_attack = 0.0
    for player in players:
        fixture_row = fixture_by_id.get(player.get("player_id"))
        source = dict(player)
        if fixture_row:
            source.update({k: fixture_row[k] for k in fixture_row if fixture_row[k] is not None})
        avail = official_availability(source)
        position = player.get("position") or (fixture_row or {}).get("position") or "MID"
        replacement = ATTACK_REPLACEMENT.get(position, 0.55)
        a_w = attacking_weight(player, fixture_row)
        d_w = defensive_weight(player, fixture_row)
        attack_full += a_w
        defence_full += d_w
        attack_eff += a_w * (avail + (1.0 - avail) * replacement)
        defence_eff += d_w * (avail + (1.0 - avail) * 0.62)
        missing_attack += a_w * (1.0 - avail)
    attack_mult = 1.0 if attack_full <= 1e-12 else attack_eff / attack_full
    defence_mult = 1.0 if defence_full <= 1e-12 else defence_full / max(defence_eff, 1e-12)
    attack_mult = min(ATTACK_CEILING, max(ATTACK_FLOOR, attack_mult))
    defence_mult = min(DEFENCE_CEILING, max(DEFENCE_FLOOR, defence_mult))
    return dict(attack_multiplier=attack_mult, defence_conceded_multiplier=defence_mult,
                missing_attack_share=(missing_attack / attack_full) if attack_full > 1e-12 else 0.0,
                attack_full=attack_full, defence_full=defence_full)


def _clip_lambda(value):
    return min(MAX_LAMBDA, max(MIN_LAMBDA, float(value)))


def apply_availability_to_team_lambdas(team_rows, player_rows, roster):
    """Scale fixture lambdas from official availability and attacking share."""
    roster_by_team = {}
    for player in roster or []:
        roster_by_team.setdefault(player.get("team_id"), []).append(player)
    fixtures_by_team = {}
    for row in player_rows:
        fixtures_by_team.setdefault((row.get("fixture_id"), row.get("team_id")), {})[
            row.get("player_id")] = row
    diagnostics = []
    for team in team_rows:
        home_id, away_id = team.get("home_team_id"), team.get("away_team_id")
        fid = team.get("fixture_id")
        home = team_availability_multipliers(
            roster_by_team.get(home_id, []), fixtures_by_team.get((fid, home_id)))
        away = team_availability_multipliers(
            roster_by_team.get(away_id, []), fixtures_by_team.get((fid, away_id)))
        old_home = team.get("model_lambda_home")
        old_away = team.get("model_lambda_away")
        if not (_finite(old_home) and _finite(old_away)):
            team["availability_impact_status"] = "unavailable_missing_lambdas"
            continue
        home_attack = home["attack_multiplier"]
        away_attack = away["attack_multiplier"]
        home_defence = home["defence_conceded_multiplier"]
        away_defence = away["defence_conceded_multiplier"]
        new_home = _clip_lambda(float(old_home) * home_attack * away_defence)
        new_away = _clip_lambda(float(old_away) * away_attack * home_defence)
        home_scale = new_home / float(old_home) if float(old_home) > 1e-12 else 1.0
        away_scale = new_away / float(old_away) if float(old_away) > 1e-12 else 1.0
        team["availability_lambda_home_unadjusted"] = float(old_home)
        team["availability_lambda_away_unadjusted"] = float(old_away)
        team["model_lambda_home"] = new_home
        team["model_lambda_away"] = new_away
        for key, scale in (("model_lambda_home_nonpenalty", home_scale),
                           ("model_lambda_home_penalty", home_scale),
                           ("model_lambda_away_nonpenalty", away_scale),
                           ("model_lambda_away_penalty", away_scale),
                           ("model_lambda_home_low", home_scale),
                           ("model_lambda_home_high", home_scale),
                           ("model_lambda_away_low", away_scale),
                           ("model_lambda_away_high", away_scale)):
            if _finite(team.get(key)):
                team[key] = float(team[key]) * scale
        team.update(odds_projection(new_home, new_away))
        for side in ("home", "away"):
            team["overall_fdr_" + side] = (
                float(team["attack_fdr_" + side]) + float(team["defence_fdr_" + side])) / 2.0
        team["availability_home_attack_multiplier"] = home_attack
        team["availability_away_attack_multiplier"] = away_attack
        team["availability_home_defence_multiplier"] = home_defence
        team["availability_away_defence_multiplier"] = away_defence
        team["availability_home_missing_attack_share"] = home["missing_attack_share"]
        team["availability_away_missing_attack_share"] = away["missing_attack_share"]
        team["availability_impact_status"] = "applied"
        diagnostics.append(dict(
            fixture_id=fid, home_lambda=new_home, away_lambda=new_away,
            home_attack_multiplier=home_attack, away_attack_multiplier=away_attack,
            home_missing_attack_share=home["missing_attack_share"],
            away_missing_attack_share=away["missing_attack_share"]))
    _sync_player_team_rates(player_rows, team_rows)
    return diagnostics


def _sync_player_team_rates(player_rows, team_rows):
    teams = {row["fixture_id"]: row for row in team_rows}
    for row in player_rows:
        team = teams.get(row.get("fixture_id"))
        if not team:
            continue
        home = row.get("team_id") == team.get("home_team_id")
        lam = team["model_lambda_home"] if home else team["model_lambda_away"]
        opp = team["model_lambda_away"] if home else team["model_lambda_home"]
        old_opp = row.get("opponent_projected_goals")
        row["team_projected_goals"] = lam
        row["opponent_projected_goals"] = opp
        np_key = "model_lambda_home_nonpenalty" if home else "model_lambda_away_nonpenalty"
        pen_key = "model_lambda_home_penalty" if home else "model_lambda_away_penalty"
        if _finite(team.get(np_key)):
            row["team_nonpenalty_projected_goals"] = team[np_key]
        if _finite(team.get(pen_key)):
            row["team_penalty_projected_goals"] = team[pen_key]
        cs = team.get("home_clean_sheet_probability" if home else "away_clean_sheet_probability")
        if _finite(cs):
            row["team_clean_sheet_probability"] = cs
        if _finite(old_opp) and float(old_opp) > 1e-12 and _finite(opp):
            scale = float(opp) / float(old_opp)
            if _finite(row.get("save_points")):
                row["save_points"] = float(row["save_points"]) * scale
            if _finite(row.get("penalty_save_points")):
                row["penalty_save_points"] = float(row["penalty_save_points"]) * scale
        row["availability_impact_applied"] = True
    return player_rows


def poisson_clean_sheet(lam):
    return exp(-max(0.0, float(lam)))


def _poisson_pmf(mu, tail=30):
    mu = max(0.0, float(mu))
    masses = [exp(-mu)]
    for k in range(1, tail + 1):
        masses.append(masses[-1] * mu / k)
    return masses


def expected_floor_poisson(mu, divisor, tail=30):
    masses = _poisson_pmf(mu, tail=tail)
    return sum((k // int(divisor)) * masses[k] for k in range(len(masses)))


def rebuild_defence_from_lambdas(player_rows):
    """Rebuild clean-sheet and goals-conceded components from current lambdas."""
    from ..player_math.minutes_bins import bins_from_flat, centers_for
    from ..player_math.points_reconcile import CS_POINTS

    for row in player_rows:
        if not row.get("decision_ready"):
            continue
        lam = row.get("opponent_projected_goals")
        if not _finite(lam):
            continue
        lam = max(0.0, float(lam))
        bins = bins_from_flat(row)
        position = row.get("position") or "MID"
        cs_pts = CS_POINTS.get(position, 0)
        cs_full = poisson_clean_sheet(lam)
        cs_partial = poisson_clean_sheet(lam * (75.0 / 90.0))
        if bins is None:
            p60 = _num(row.get("sixty_minute_probability"))
            cs_hit = p60 * cs_full
            gc = 0.0
            if position in ("GK", "GKP", "DEF"):
                gc = -expected_floor_poisson(lam * _num(row.get("expected_minutes")) / 90.0, 2)
        else:
            centers = centers_for(row)
            cs_hit = bins["60-89"] * cs_partial + bins["90"] * cs_full
            gc = 0.0
            if position in ("GK", "GKP", "DEF"):
                for name, mass in bins.items():
                    minutes = centers[name]
                    if minutes <= 0 or mass <= 0:
                        continue
                    gc += mass * (-expected_floor_poisson(lam * minutes / 90.0, 2))
        row["clean_sheet_earning_probability"] = cs_hit
        row["clean_sheet_points"] = cs_hit * cs_pts
        row["player_clean_sheet_probability"] = cs_full
        row["team_clean_sheet_probability"] = cs_full
        if position in ("GK", "GKP", "DEF"):
            row["goals_conceded_deduction"] = gc
        else:
            row["goals_conceded_deduction"] = 0.0
    return player_rows
