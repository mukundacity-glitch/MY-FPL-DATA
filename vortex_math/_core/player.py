from typing import Any

FDR_MULT = {1: 1.25, 2: 1.13, 3: 1.00, 4: 0.88, 5: 0.76}

def _f(v: Any, default: float = 0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def xmins_estimate(player: dict, summary: dict | None = None) -> tuple[int, str, list[int]]:
    summary = summary or {}
    hist = summary.get("history", [])[-6:]
    recent = [int(_f(h.get("minutes"))) for h in hist]
    if hist:
        weights = [0.05, 0.08, 0.12, 0.18, 0.24, 0.33][-len(hist):]
        weighted = sum(m * w for m, w in zip(recent, weights)) / max(sum(weights), 1e-9)
        # Reward repeated starts, but do not erase sub risk.
        starts90 = sum(1 for h in hist[-4:] if (h.get("starts") if h.get("starts") is not None else _f(h.get("minutes")) >= 60))
        if starts90 >= 4:
            weighted = max(weighted, 78)
        elif starts90 == 3:
            weighted = max(weighted, 72)
        conf = "high" if len(hist) >= 4 else "medium"
    else:
        raise ValueError("Recent history required")
    chance = player.get("chance_of_playing_next_round")
    if chance is not None:
        weighted *= max(0.0, min(1.0, _f(chance) / 100.0))
    status = player.get("status", "a")
    if status == "i": weighted *= 0.12
    elif status == "d": weighted *= 0.65
    elif status == "s": weighted = 0
    elif status == "u": weighted *= 0.45
    return int(max(0, min(90, round(weighted)))), conf, recent


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _rate90(player: dict, per90_key: str, total_key: str, actual_fallback_key: str | None = None) -> float:
    """Return a per-90 rate using the live FPL per-90 field when present.

    If that field is absent, derive it from the season total/minutes.  For xG/xA
    only, an actual-goal/assist rate is allowed as a damped fallback so that a
    brand-new API schema does not collapse projections to appearance points.
    """
    direct = _f(player.get(per90_key))
    if direct > 0:
        return direct
    mins = _f(player.get("minutes"))
    total = _f(player.get(total_key))
    if mins > 0 and total > 0:
        return total * 90.0 / mins
    if actual_fallback_key and mins > 0:
        actual = _f(player.get(actual_fallback_key))
        if actual > 0:
            return 0.78 * actual * 90.0 / mins
    return 0.0


def _appearance_components(xmins: int) -> tuple[float, float, float]:
    """Approximate expected appearance points and 60-minute probability."""
    xm = _clamp(float(xmins), 0.0, 90.0)
    if xm <= 0:
        return 0.0, 0.0, 0.0
    # Probability of any appearance rises quickly; 60+ probability is the
    # slower-moving component that matters for the second appearance point/CS.
    p_play = _clamp(xm / 55.0, 0.05, 0.995) if xm < 55 else 0.995
    p60 = p_play * _clamp((xm - 25.0) / 50.0, 0.0, 1.0)
    return p_play + p60, p_play, p60


def fixture_projection(player, mins, home, attack_fdr, cs_prob):
    fdr = round(attack_fdr)
    pos = int(player.get("element_type", 3))
    xm = int(_clamp(mins, 0, 90))
    min_factor = xm / 90.0
    app_pts, p_play, p60 = _appearance_components(xm)

    xg90 = _rate90(player, "expected_goals_per_90", "expected_goals", "goals_scored")
    xa90 = _rate90(player, "expected_assists_per_90", "expected_assists", "assists")
    goal_value = {1: 10.0, 2: 6.0, 3: 5.0, 4: 4.0}.get(pos, 4.0)
    attack_factor = FDR_MULT.get(fdr, 1.0) * (1.035 if home else 0.975)
    goal_pts = xg90 * min_factor * goal_value * attack_factor
    assist_pts = xa90 * min_factor * 3.0 * attack_factor

    if pos in (1, 2):
        cs_pts = 4.0 * cs_prob * p60
    elif pos == 3:
        cs_pts = 1.0 * cs_prob * p60
    else:
        cs_pts = 0.0

    saves90 = _rate90(player, "saves_per_90", "saves") if pos == 1 else 0.0
    save_factor = {1: 0.90, 2: 0.95, 3: 1.00, 4: 1.08, 5: 1.15}.get(fdr, 1.0)
    save_pts = (saves90 * min_factor * save_factor / 3.0) if pos == 1 else 0.0

    season_mins = max(0.0, _f(player.get("minutes")))
    starts = max(0.0, _f(player.get("starts")))
    bonus90 = (_f(player.get("bonus")) * 90.0 / season_mins) if season_mins >= 90 else 0.0
    bonus_pts = min(1.05, bonus90 * min_factor * 0.50)

    # Defensive contribution points were retained for 2026/27.  Different API
    # schema versions have used/experimented with different field names, so read
    # defensively.  If the public API has no usable DC history yet, this remains
    # zero rather than inventing player-specific data.
    # Actual action totals are not awarded fantasy points. Use only explicit
    # hit counts or an explicitly named fantasy-point total for this component.
    dc_hits = player.get('defensive_contribution_hits')
    if dc_hits is None:
        points=player.get('defensive_contribution_points',player.get('defensive_contribution_pts'))
        dc_hits = _f(points)/2 if points is not None else None
    dc_pts = 0.0
    appearances = max(starts,_f(player.get('appearances')))
    if pos in (2,3,4) and appearances>0 and dc_hits is not None:
        dc_pts=2.0*_clamp(_f(dc_hits)/appearances,0.0,1.0)*p60

    yellow90 = (_f(player.get("yellow_cards")) * 90.0 / season_mins) if season_mins >= 90 else 0.0
    red90 = (_f(player.get("red_cards")) * 90.0 / season_mins) if season_mins >= 90 else 0.0
    discipline = -(yellow90 + 3.0 * red90) * min_factor

    # Direct card and contribution adjustments worsened error in 13/14 folds.
    # Retain their values separately for consumers, outside the selected total.
    model = app_pts + goal_pts + assist_pts + cs_pts + save_pts + bonus_pts

    return dict(xpts=round(_clamp(model,0,20),2), xmins=xm,
                expected_goals=goal_pts/goal_value, expected_assists=assist_pts/3,
                appearance_probability=p_play, sixty_probability=p60,
                clean_sheet_probability=cs_prob, appearance_points=app_pts,
                goal_points=goal_pts, assist_points=assist_pts, clean_sheet_points=cs_pts,
                save_points=save_pts, bonus_points=bonus_pts, defcon_points=dc_pts,
                discipline_points=discipline, adjustments_in_xpts=False)
