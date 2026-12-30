"""Live chip-timing planner across both FPL halves.

2026/27 chips exist in a first-half pool (through GW19) and a second-half
pool (GW20-38). Unused first-half chips expire. One chip per Gameweek.
Free Hit is not scheduled in GW1 or in consecutive Gameweeks.
"""
from math import isfinite

CHIPS = ("wildcard", "free_hit", "bench_boost", "triple_captain")
FIRST_HALF_END = 19


def half_for(gameweek):
    if type(gameweek) is not int or not 1 <= gameweek <= 38:
        raise ValueError("Invalid gameweek")
    return 1 if gameweek <= FIRST_HALF_END else 2


def _finite(value):
    return type(value) in (int, float) and isfinite(value)


def chip_windows(start_gameweek, used=()):
    used_keys = {(u["gameweek"], u["chip"], half_for(u["gameweek"])) for u in used}
    windows = []
    for chip in CHIPS:
        for half, lo, hi in ((1, 1, FIRST_HALF_END), (2, FIRST_HALF_END + 1, 38)):
            already = any(c == chip and h == half for _, c, h in used_keys)
            remaining = [gw for gw in range(max(start_gameweek, lo), hi + 1)]
            windows.append(dict(chip=chip, half=half, expires_after=hi,
                                available=not already and bool(remaining),
                                remaining_gameweeks=remaining if not already else []))
    return windows


def _week_points(weekly, pid, gw):
    for row in weekly:
        if row["player_id"] == pid and row["gameweek"] == gw:
            value = row.get("analytical_xpts", row.get("gameweek_expected_points"))
            return float(value) if _finite(value) and row.get("decision_ready") is not False else None
    return None


def score_chips(*, weekly, start_gameweek, squad=None, lineups=None, used=(),
                wildcard_gain=None, freehit_gain=None):
    """Score remaining chip windows from published expected points.

    squad: optional 15 player ids. Without a squad, Bench Boost and Triple
    Captain use the published generic lineup when provided.
    """
    windows = chip_windows(start_gameweek, used)
    scores = []
    lineup_by_gw = {row["gameweek"]: row for row in (lineups or [])}
    for window in windows:
        if not window["available"]:
            scores.append(dict(window, recommended_gameweek=None, expected_gain=None,
                               status="unavailable"))
            continue
        best = None
        for gw in window["remaining_gameweeks"]:
            gain = None
            if window["chip"] == "bench_boost":
                lineup = lineup_by_gw.get(gw)
                if lineup and squad:
                    bench = lineup.get("bench") or []
                    vals = [_week_points(weekly, pid, gw) for pid in bench]
                    if all(v is not None for v in vals):
                        gain = sum(vals)
                elif squad:
                    vals = [_week_points(weekly, pid, gw) for pid in squad]
                    if all(v is not None for v in vals):
                        ranked = sorted(vals, reverse=True)
                        gain = sum(ranked[11:15])
            elif window["chip"] == "triple_captain":
                lineup = lineup_by_gw.get(gw)
                cap = None if not lineup else lineup.get("captain")
                if cap is None and squad:
                    vals = [(pid, _week_points(weekly, pid, gw)) for pid in squad]
                    if all(v is not None for _, v in vals):
                        cap = max(vals, key=lambda item: (item[1], -item[0]))[0]
                if cap is not None:
                    gain = _week_points(weekly, cap, gw)
            elif window["chip"] == "free_hit":
                if freehit_gain and gw in freehit_gain:
                    gain = freehit_gain[gw]
                else:
                    vals = [row.get("analytical_xpts") for row in weekly
                            if row["gameweek"] == gw and _finite(row.get("analytical_xpts"))]
                    if vals:
                        top = sorted(vals, reverse=True)[:11]
                        gain = sum(top) + max(top)
                        if squad:
                            current = [_week_points(weekly, pid, gw) for pid in squad]
                            if all(v is not None for v in current):
                                gain = gain - (sum(sorted(current, reverse=True)[:11])
                                               + max(current))
            elif window["chip"] == "wildcard":
                if wildcard_gain and gw in wildcard_gain:
                    gain = wildcard_gain[gw]
                else:
                    horizon = [w for w in range(gw, min(39, gw + 5))]
                    vals = []
                    for week in horizon:
                        week_vals = [row.get("analytical_xpts") for row in weekly
                                     if row["gameweek"] == week and _finite(row.get("analytical_xpts"))]
                        if week_vals:
                            vals.append(sum(sorted(week_vals, reverse=True)[:15]))
                    gain = sum(vals) if vals else None
            if gain is None or not _finite(gain):
                continue
            # Prefer earlier use when a first-half chip is close to expiry.
            urgency = 0.15 * max(0, 3 - (window["expires_after"] - gw)) if window["half"] == 1 else 0.0
            key = (gain + urgency, -gw)
            if best is None or key > best[0]:
                best = (key, gw, gain)
        if best is None:
            scores.append(dict(window, recommended_gameweek=None, expected_gain=None,
                               status="insufficient_forecast"))
        else:
            scores.append(dict(window, recommended_gameweek=best[1], expected_gain=best[2],
                               status="ready"))
    chosen = []
    occupied = set()
    ready = [s for s in scores if s["status"] == "ready"]
    ready.sort(key=lambda s: (-(s["expected_gain"] or 0), s["recommended_gameweek"], s["chip"]))
    last_fh = None
    for row in ready:
        gw = row["recommended_gameweek"]
        if gw in occupied:
            continue
        if row["chip"] == "free_hit" and (gw == 1 or last_fh in (gw - 1, gw + 1)):
            continue
        occupied.add(gw)
        if row["chip"] == "free_hit":
            last_fh = gw
        chosen.append(dict(chip=row["chip"], half=row["half"], gameweek=gw,
                           expected_gain=row["expected_gain"],
                           expires_after=row["expires_after"]))
    return dict(status="ready", start_gameweek=start_gameweek,
                first_half_end=FIRST_HALF_END, windows=scores, plan=chosen,
                rules="two_half_pools_one_chip_per_gameweek")
