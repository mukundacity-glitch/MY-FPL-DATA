"""Shadow-only, offline Day 2 scene-2 next-GW minutes and points kernel.

Exact arithmetic from DAY2_source.ipynb (code cell 4, VORTEX-xMINS-2.2-CARD14).
Do not use the legacy ep_next/PPG route as the canonical VORTEX xPts model.
No execution of notebooks, web requests, media work, or live production changes.
Excluded: pool seeding, editorial rank, downstream graphics and speech.
"""
from datetime import datetime as _s2_datetime
from math import isfinite

from ..ingestion.point_in_time import instant

S2_MODEL_CONFIG = {
    "model_version": "VORTEX-xMINS-2.2-CARD14",
    "recent_window": 8,
    "candidate_pool_size": 100,
    "display_size": 14,
    "shortlist_size": 14,
    "featured_size": 4,
    "remaining_size": 10,
    "comparison_size": 4,
    "weights_start": {
        "recent_starts": 0.30,
        "season_starts": 0.15,
        "recent_minutes": 0.15,
        "manager_usage": 0.15,
        "availability": 0.15,
        "competition_fixture": 0.10,
    },
    "weights_elite": {
        # Hero cards are primarily one-Gameweek xPts + xMins decisions.
        "expected_points": 0.34,
        "expected_minutes": 0.26,
        "start_probability": 0.18,
        "fixture_quality": 0.10,
        "form": 0.05,
        "price_efficiency": 0.04,
        "market_confidence": 0.03,
    },
    "status_availability": {"a": 1.00, "d": 0.70, "i": 0.05, "s": 0.00, "u": 0.00},
    "bench_appearance_floor": 0.22,
    "default_start_minutes": 78.0,
    "default_sub_minutes": 16.0,
    "rival_penalty": 0.24,
    "congestion_days": 4.0,
    "congestion_factor": 0.82,
    "projection_fixture_swing": 0.22,
    "range_low_quantile": 0.20,
    "range_high_quantile": 0.85,
    "classification": {
        "anchor_start": 0.82,
        "anchor_minutes": 72.0,
        "trap_start": 0.62,
        "differential_ownership": 10.0,
        "differential_minutes": 65.0,
        "avoid_availability": 0.45,
        "aggressive_start": 0.78,
    },
    "risk": {"low": 22.0, "medium": 38.0},
}


def _s2_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def _s2_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)


def _s2_clamp(value, low=0.0, high=1.0):
    return max(float(low), min(float(high), float(value)))


def _s2_mean(values, default=0.0):
    vals = [float(v) for v in values if v is not None]
    return sum(vals) / len(vals) if vals else float(default)


def _s2_weighted_mean(values, default=0.0):
    vals = [float(v) for v in values]
    if not vals:
        return float(default)
    weights = list(range(1, len(vals) + 1))
    return sum(v * w for v, w in zip(vals, weights)) / sum(weights)


def _s2_weighted_quantile(outcomes, q):
    pairs = sorted((float(v), max(0.0, float(p))) for v, p in outcomes)
    total = sum(p for _, p in pairs)
    if total <= 0:
        return 0.0
    threshold = _s2_clamp(q) * total
    running = 0.0
    for value, prob in pairs:
        running += prob
        if running >= threshold:
            return value
    return pairs[-1][0]


def _s2_kickoff_dt(value):
    if not value:
        return None
    try:
        return _s2_datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except Exception:
        return None


def _s2_availability(p):
    chance = p.get("chance_of_playing_next_round")
    if chance is not None:
        return _s2_clamp(_s2_float(chance) / 100.0)
    return _s2_clamp(S2_MODEL_CONFIG["status_availability"].get(str(p.get("status") or "a"), 0.65))


def day2_usage_projection(player, *, history, rivals, next_fixtures, following_fixtures,
                          target_gw, observed_at, target_deadline, day1=None):
    """Analyze an already eligible player from an admitted dated input snapshot.

    History must contain unique completed fixtures strictly before the forecast;
    rivals are the eligible club/position peer pool, including or excluding self.
    Empty next GW returns None (the original skips blanks). Ambiguous doubles
    are refused: the notebook's one-row fixture map silently overwrites them.
    Supply a dated, matched Day 1 package only if it exists; each actual source
    is returned separately so the official ep_next fallback is never disguised.
    """
    cutoff, observed = instant(target_deadline), instant(observed_at)
    if not observed < cutoff or type(target_gw) is not int or not 1 <= target_gw <= 38:
        raise ValueError("Day 2 input must be observed before its target deadline")
    if type(player["id"]) is not int or player["id"] < 1 or not player["team"] or not player["element_type"]:
        raise ValueError("Invalid Day 2 player identity")
    if _s2_availability(player) <= 0 or player.get("status") in ("s", "u"):
        return None
    if not next_fixtures:
        return None
    if len(next_fixtures) != 1 or len(following_fixtures) > 1:
        raise ValueError("Ambiguous Day 2 double-gameweek fixture input")
    team_id, pos_id = player["team"], player["element_type"]
    fixture_map = {}
    for gw, rows in ((target_gw, next_fixtures), (target_gw + 1, following_fixtures)):
        for f in rows:
            if (f.get("team") != team_id or f.get("gameweek") != gw or type(f.get("fdr")) is not int
                    or not 1 <= f["fdr"] <= 5 or instant(f["kickoff"]) < cutoff or gw > 38):
                raise ValueError("Unverified Day 2 fixture context")
            fixture_map[gw] = f
    if any((q["team"], q["element_type"]) != (team_id, pos_id) for q in rivals):
        raise ValueError("Day 2 competition requires same club/position peers")
    if len({q["id"] for q in rivals}) != len(rivals):
        raise ValueError("Duplicate Day 2 peer")
    dates = [instant(h["kickoff_time"]) for h in history]
    if (dates != sorted(dates) or any(t >= observed for t in dates)
            or len({h["fixture"] for h in history}) != len(history)
            or any(not 1 <= h["round"] < target_gw or type(h.get("minutes")) is not int
                   or not 0 <= h["minutes"] <= 90 for h in history)):
        raise ValueError("Invalid, duplicated, unordered, or future Day 2 history")
    if day1 is not None and (day1.get("player_id") != player["id"] or day1.get("target_gameweek") != target_gw
            or instant(day1["target_deadline"]) != cutoff or instant(day1["observed_at"]) > observed):
        raise ValueError("Day 1 package does not match the as-of Day 2 target")
    if day1 is not None:
        for k in ("current_gw_expected_minutes", "current_gw_xpts", "final_gameweek_xpts"):
            if day1.get(k) is not None and not isfinite(float(day1[k])):
                raise ValueError("Nonfinite Day 1 projected value")
    _s2_fixture_map = {team_id: fixture_map}
    _s2_context_gws = list(fixture_map)
    _s2_by_team_pos = {(team_id, pos_id): rivals}
    _s2_seeded = [player]
    _s2_history = {player["id"]: history}
    _s2_day1_current = day1 is not None
    _s2_day1_pool_by_id = {player["id"]: day1}
    def _s2_congestion_factor(team_id):
        rows = [_s2_fixture_map.get(team_id, {}).get(g) for g in _s2_context_gws[:2]]
        rows = [r for r in rows if r]
        if len(rows) < 2:
            return 1.0
        a, b = _s2_kickoff_dt(rows[0].get("kickoff")), _s2_kickoff_dt(rows[1].get("kickoff"))
        if not a or not b:
            return 1.0
        days = abs((b - a).total_seconds()) / 86400.0
        return S2_MODEL_CONFIG["congestion_factor"] if days < S2_MODEL_CONFIG["congestion_days"] else 1.0

    for p in _s2_seeded:
        pid = _s2_int(p.get("id"))
        hist = list(_s2_history.get(pid, []))
        recent = hist[-S2_MODEL_CONFIG["recent_window"]:]
        recent_minutes = [_s2_int(h.get("minutes")) for h in recent]
        recent_starts = []
        for h in recent:
            if h.get("starts") is not None:
                recent_starts.append(1.0 if _s2_int(h.get("starts")) > 0 else 0.0)
            else:
                recent_starts.append(1.0 if _s2_int(h.get("minutes")) >= 45 else 0.0)
        start_minutes = [m for m, s in zip(recent_minutes, recent_starts) if s > 0 and m > 0]
        sub_minutes = [m for m, s in zip(recent_minutes, recent_starts) if s <= 0 and m > 0]
        recent_start_rate = _s2_mean(recent_starts, 0.0)
        recent_minutes_norm = _s2_clamp(_s2_mean(recent_minutes, 0.0) / 90.0)
        manager_usage = _s2_clamp(_s2_weighted_mean([m / 90.0 for m in recent_minutes], 0.0))
        season_games = max(1, len(hist))
        season_start_rate = _s2_clamp(_s2_int(p.get("starts")) / season_games)
        availability = _s2_availability(p)

        team_id = _s2_int(p.get("team"))
        pos_id = _s2_int(p.get("element_type"))
        own_ep = _s2_float(p.get("ep_next"))
        rivals = _s2_by_team_pos.get((team_id, pos_id), [])
        stronger = sum(1 for q in rivals if q.get("id") != p.get("id") and _s2_float(q.get("ep_next")) > own_ep)
        competition_score = 1.0 / (1.0 + S2_MODEL_CONFIG["rival_penalty"] * stronger)

        next_fixture = _s2_fixture_map.get(team_id, {}).get(int(target_gw))
        if not next_fixture:
            continue
        next_fdr = _s2_int(next_fixture.get("fdr"), 3)
        fixture_quality = _s2_clamp(1.0 - ((next_fdr - 1.0) / 4.0))
        context_score = _s2_clamp(0.72 * competition_score + 0.28 * (fixture_quality * _s2_congestion_factor(team_id)))

        components = {
            "recent_starts": recent_start_rate,
            "season_starts": season_start_rate,
            "recent_minutes": recent_minutes_norm,
            "manager_usage": manager_usage,
            "availability": availability,
            "competition_fixture": context_score,
        }
        start_prob = sum(S2_MODEL_CONFIG["weights_start"][k] * components[k] for k in S2_MODEL_CONFIG["weights_start"])
        start_prob = _s2_clamp(start_prob) * availability

        sub_rate = _s2_mean([1.0 if (s <= 0 and m > 0) else 0.0 for m, s in zip(recent_minutes, recent_starts)], 0.0)
        bench_base = max(sub_rate, S2_MODEL_CONFIG["bench_appearance_floor"])
        bench_prob = _s2_clamp((1.0 - start_prob) * availability * bench_base, 0.0, 1.0 - start_prob)
        no_app_prob = _s2_clamp(1.0 - start_prob - bench_prob)

        season_start_fallback = (
            _s2_int(p.get("minutes")) / max(1, _s2_int(p.get("starts")))
            if _s2_int(p.get("starts")) > 0 else S2_MODEL_CONFIG["default_start_minutes"]
        )
        m_start = _s2_clamp(_s2_mean(start_minutes, season_start_fallback), 0.0, 90.0)
        m_sub = _s2_clamp(_s2_mean(sub_minutes, S2_MODEL_CONFIG["default_sub_minutes"]), 0.0, 45.0)

        expected_minutes = _s2_clamp(start_prob * m_start + bench_prob * m_sub, 0.0, 90.0)
        projection_source = "DAY2_LIVE_USAGE_MODEL"
        _d1 = _s2_day1_pool_by_id.get(pid, {}) if _s2_day1_current else {}
        if _d1:
            _d1_xmins = _s2_float(_d1.get("current_gw_expected_minutes"), -1.0)
            if 0.0 <= _d1_xmins <= 90.0:
                expected_minutes = _d1_xmins
                projection_source = "DAY1_PHASE10_11"
        outcomes = [(0.0, no_app_prob), (m_sub, bench_prob), (m_start, start_prob)]
        minutes_low = _s2_weighted_quantile(outcomes, S2_MODEL_CONFIG["range_low_quantile"])
        minutes_high = _s2_weighted_quantile(outcomes, S2_MODEL_CONFIG["range_high_quantile"])

        ppg = _s2_float(p.get("points_per_game"))
        ep_next = _s2_float(p.get("ep_next"))
        expected_points = ep_next if ep_next > 0 else ppg * (expected_minutes / 90.0)
        if _d1:
            _d1_xpts = _s2_float(_d1.get("final_gameweek_xpts"), -1.0)
            if _d1_xpts < 0:
                _d1_xpts = _s2_float(_d1.get("current_gw_xpts"), -1.0)
            if _d1_xpts >= 0:
                expected_points = _d1_xpts
                projection_source = "DAY1_PHASE10_11"
        mins_from_day1 = bool(_d1) and 0 <= _s2_float(_d1.get("current_gw_expected_minutes"), -1) <= 90
        pts_from_day1 = bool(_d1) and _d1_xpts >= 0
        return {"player_id": pid, "gameweek": target_gw, "expected_minutes": expected_minutes,
                "xpts": expected_points, "start_probability": start_prob, "bench_probability": bench_prob,
                "no_appearance_probability": no_app_prob, "minutes_low": minutes_low, "minutes_high": minutes_high,
                "minutes_source": "DAY1_PHASE10_11" if mins_from_day1 else "DAY2_LIVE_USAGE_MODEL",
                "points_source": "DAY1_PHASE10_11" if pts_from_day1 else "official_ep_next" if ep_next > 0 else "points_per_game_scaled"}
