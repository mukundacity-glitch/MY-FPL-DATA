"""Explicit 4-bin minutes distribution for published FPL Data rows.

Bins are ``0``, ``1-59``, ``60-89`` and ``90``. Masses stay coherent with
appearance, start and 60+ probabilities:

    p_min_0 = 1 - p_appear
    p_min_1_59 = p_appear - p_60+
    p_min_60_89 + p_min_90 = p_60+

The 60-89 vs 90 split is a two-stage role and recent-minutes conditional
model. Goalkeepers and high-minute defenders keep a high P(90 | 60+).
Wingers, forwards and players returning from knocks keep more 60-89 mass.
"""
from math import isfinite

BINS = ("0", "1-59", "60-89", "90")
CENTERS = {"0": 0.0, "1-59": 30.0, "60-89": 75.0, "90": 90.0}
POSITION_60_89_CENTER = {"GK": 82.0, "GKP": 82.0, "DEF": 78.0, "MID": 72.0, "FWD": 70.0}
EPS = 1e-12

# Prior P(90 | 60+) by FPL position. Role, minutes and knocks adjust this.
P90_GIVEN_60_PRIOR = {"GK": 0.93, "GKP": 0.93, "DEF": 0.80, "MID": 0.62, "FWD": 0.56}


def _finite(value):
    return type(value) in (int, float) and isfinite(value)


def _clip01(value):
    return min(1.0, max(0.0, float(value)))


def empty_bins():
    return {"0": 1.0, "1-59": 0.0, "60-89": 0.0, "90": 0.0}


def bins_from_flat(row):
    keys = ("p_min_0", "p_min_1_59", "p_min_60_89", "p_min_90")
    if all(_finite(row.get(k)) for k in keys):
        return {"0": float(row["p_min_0"]), "1-59": float(row["p_min_1_59"]),
                "60-89": float(row["p_min_60_89"]), "90": float(row["p_min_90"])}
    bins = row.get("minutes_bins")
    if isinstance(bins, dict) and all(_finite(bins.get(k)) for k in BINS):
        return {k: float(bins[k]) for k in BINS}
    return None


def normalize_bins(bins):
    values = [_clip01(bins.get(k, 0.0)) for k in BINS]
    total = sum(values)
    if total <= EPS:
        return empty_bins()
    scaled = [v / total for v in values]
    # Absorb residual into the largest bin so the published masses sum to 1.
    residual = 1.0 - sum(scaled)
    idx = max(range(4), key=lambda i: scaled[i])
    scaled[idx] += residual
    return {k: scaled[i] for i, k in enumerate(BINS)}


def bins_coherent(bins, p_appear, p60, tol=1e-9):
    if bins is None:
        return False
    if any(bins[k] < -tol for k in BINS):
        return False
    if abs(sum(bins[k] for k in BINS) - 1.0) > tol:
        return False
    if abs(bins["0"] - (1.0 - p_appear)) > 1e-8:
        return False
    if abs(bins["1-59"] - (p_appear - p60)) > 1e-8:
        return False
    if abs((bins["60-89"] + bins["90"]) - p60) > 1e-8:
        return False
    return True


def centers_for(row=None):
    centers = dict(CENTERS)
    if row:
        centers["60-89"] = POSITION_60_89_CENTER.get(row.get("position") or "MID", 72.0)
    return centers


def expected_minutes_from_bins(bins, row=None):
    centers = centers_for(row)
    return sum(bins[k] * centers[k] for k in BINS)


def _knock_factor(row):
    status = str(row.get("status") or "").lower()
    chance = row.get("chance_of_playing_next_round", row.get("availability_probability"))
    factor = 1.0
    if status in ("d", "i"):
        factor *= 0.72
    if _finite(chance):
        value = float(chance)
        if value > 1.0:
            value = value / 100.0
        if value < 1.0:
            factor *= 0.55 + 0.45 * _clip01(value)
    return factor


def p90_given_sixty(row, p_appear, p60, expected_minutes):
    """Two-stage P(90 | 60+) from role, implied long-bin minutes and knocks."""
    if p60 <= EPS:
        return 0.0
    position = row.get("position") or "MID"
    prior = P90_GIVEN_60_PRIOR.get(position, 0.62)
    p_short = max(0.0, p_appear - p60)
    implied = None
    if _finite(expected_minutes):
        long_minutes = (float(expected_minutes) - p_short * CENTERS["1-59"]) / p60
        mid = centers_for(row)["60-89"]
        implied = _clip01((long_minutes - mid) / (CENTERS["90"] - mid))
    blended = prior if implied is None else 0.55 * prior + 0.45 * implied
    # High recent minutes / nailed starters stay closer to 90.
    start = row.get("start_probability")
    if _finite(start) and p_appear > EPS:
        start_share = _clip01(float(start) / max(p_appear, EPS))
        blended = blended * (0.85 + 0.15 * start_share)
    blended *= _knock_factor(row)
    # Forwards and wide attackers are substituted more often after 60.
    role = str(row.get("set_piece_role") or "")
    if position in ("MID", "FWD") and "PEN1" not in role:
        blended *= 0.97
    return _clip01(blended)


def split_sixty(row, p_appear, p_start, p60, expected_minutes):
    p90_share = p90_given_sixty(row, p_appear, p60, expected_minutes)
    p90 = p60 * p90_share
    p6089 = p60 - p90
    bins = {
        "0": max(0.0, 1.0 - p_appear),
        "1-59": max(0.0, p_appear - p60),
        "60-89": max(0.0, p6089),
        "90": max(0.0, p90),
    }
    return normalize_bins(bins)


def write_bins(row, bins):
    bins = normalize_bins(bins)
    return write_exact_bins(row, bins)


def write_exact_bins(row, bins):
    """Publish already-coherent bin masses without a second renormalisation."""
    published = {k: float(bins[k]) for k in BINS}
    row["minutes_bins"] = dict(published)
    row["p_min_0"] = published["0"]
    row["p_min_1_59"] = published["1-59"]
    row["p_min_60_89"] = published["60-89"]
    row["p_min_90"] = published["90"]
    return published


def finalize_minutes_contract(row):
    """Project one published row onto the minutes probability and 4-bin contract.

    Congestion writes appearance as ``1 - bins["0"]``. Later xPts reconciliation
    rebuilds appearance as the sum of the three playing bins. Those two floats
    can differ by one ULP, which leaves ``start_probability`` above appearance
    and fails the published ordering check. This repair keeps the model masses
    and restores exact identities.
    """
    if row.get("decision_ready") is False or row.get("coverage") == "pending":
        return row
    if row.get("coverage") == "blank":
        write_exact_bins(row, empty_bins())
        row["appearance_probability"] = 0.0
        row["start_probability"] = 0.0
        row["sixty_minute_probability"] = 0.0
        row["expected_minutes"] = 0.0
        row["p_appear"] = 0.0
        row["p_start"] = 0.0
        row["p_60+"] = 0.0
        return row
    appear = row.get("appearance_probability", row.get("appearance_any_probability"))
    start = row.get("start_probability", row.get("start_any_probability"))
    p60 = row.get("sixty_minute_probability", row.get("sixty_any_probability"))
    if not all(_finite(v) for v in (appear, start, p60)):
        return row
    bins = bins_from_flat(row)
    if bins is not None:
        appear = _clip01(1.0 - _clip01(bins["0"]))
        p60 = _clip01(bins["60-89"] + bins["90"])
        long_mass = bins["60-89"] + bins["90"]
        share90 = 0.0 if long_mass <= EPS else _clip01(bins["90"] / long_mass)
    else:
        appear, start, p60 = _clip01(appear), _clip01(start), _clip01(p60)
        share90 = None
    appear = max(_clip01(appear), _clip01(start), _clip01(p60))
    start = min(appear, max(_clip01(start), _clip01(p60)))
    p60 = min(_clip01(p60), start)
    if share90 is None:
        bins = split_sixty(row, appear, start, p60, row.get("expected_minutes"))
        write_bins(row, bins)
        appear = _clip01(1.0 - row["minutes_bins"]["0"])
        p60 = _clip01(row["minutes_bins"]["60-89"] + row["minutes_bins"]["90"])
        start = min(appear, max(start, p60))
        p60 = min(p60, start)
        long_mass = row["minutes_bins"]["60-89"] + row["minutes_bins"]["90"]
        share90 = 0.0 if long_mass <= EPS else _clip01(row["minutes_bins"]["90"] / long_mass)
    bins = {
        "0": max(0.0, 1.0 - appear),
        "1-59": max(0.0, appear - p60),
        "90": max(0.0, p60 * (0.0 if share90 is None else share90)),
        "60-89": 0.0,
    }
    bins["60-89"] = max(0.0, p60 - bins["90"])
    bins["0"] = max(0.0, 1.0 - (bins["1-59"] + bins["60-89"] + bins["90"]))
    write_exact_bins(row, bins)
    appear = 1.0 - bins["0"]
    p60 = bins["60-89"] + bins["90"]
    start = min(appear, max(start, p60))
    row["appearance_probability"] = appear
    row["start_probability"] = start
    row["sixty_minute_probability"] = p60
    minutes = expected_minutes_from_bins(bins, row)
    from .minutes_coherence import minutes_support
    low, high = minutes_support(appear, p60)
    row["expected_minutes"] = min(max(minutes, low), high)
    row["p_appear"] = appear
    row["p_start"] = start
    row["p_60+"] = p60
    if _finite(row.get("appearance_points")):
        repaired_points = appear + p60
        delta = repaired_points - float(row["appearance_points"])
        row["appearance_points"] = repaired_points
        for key in ("fixture_expected_points", "analytical_xpts", "gameweek_expected_points"):
            if _finite(row.get(key)):
                row[key] = float(row[key]) + delta
    return row


def clear_bins(row):
    row["minutes_bins"] = None
    row["p_min_0"] = None
    row["p_min_1_59"] = None
    row["p_min_60_89"] = None
    row["p_min_90"] = None
    return row


def attach_minutes_bins(row):
    """Write a coherent 4-bin distribution onto one fixture or weekly row."""
    if row.get("decision_ready") is False or row.get("coverage") == "pending":
        return clear_bins(row)
    if row.get("coverage") == "blank":
        bins = write_bins(row, empty_bins())
        row["appearance_probability"] = 0.0
        row["start_probability"] = 0.0
        row["sixty_minute_probability"] = 0.0
        row["expected_minutes"] = 0.0
        return row
    appear = row.get("appearance_probability", row.get("appearance_any_probability"))
    start = row.get("start_probability", row.get("start_any_probability"))
    p60 = row.get("sixty_minute_probability", row.get("sixty_any_probability"))
    minutes = row.get("expected_minutes")
    if not all(_finite(v) for v in (appear, start, p60)):
        return clear_bins(row)
    appear, start, p60 = _clip01(appear), _clip01(start), _clip01(p60)
    appear = max(appear, start, p60)
    start = min(appear, max(start, p60))
    p60 = min(p60, start)
    bins = split_sixty(row, appear, start, p60, minutes)
    write_bins(row, bins)
    row["appearance_probability"] = 1.0 - bins["0"]
    row["sixty_minute_probability"] = bins["60-89"] + bins["90"]
    row["start_probability"] = min(row["appearance_probability"],
                                   max(start, row["sixty_minute_probability"]))
    row["expected_minutes"] = expected_minutes_from_bins(bins, row)
    row["p_appear"] = row["appearance_probability"]
    row["p_start"] = row["start_probability"]
    row["p_60+"] = row["sixty_minute_probability"]
    return finalize_minutes_contract(row)


def apply_congestion_shift(row, congestion):
    """Shift mass from 90 toward earlier bins using congestion severity."""
    bins = bins_from_flat(row)
    if bins is None:
        return row
    severity = 0.0
    rotation = 0.5
    if isinstance(congestion, dict):
        severity = float(congestion.get("severity") or 0.0)
        rotation = float(congestion.get("role_rotation_weight") or 0.5)
    severity = _clip01(severity)
    rotation = _clip01(rotation)
    if severity <= EPS or bins["90"] <= EPS:
        return row
    # Nailed keepers/CBs lose less 90-mass than high-sub attackers.
    move90 = bins["90"] * severity * (0.25 + 0.75 * rotation)
    move90 = min(move90, bins["90"])
    bins["90"] -= move90
    to_6089 = move90 * (0.70 - 0.20 * severity)
    remainder = move90 - to_6089
    to_short = remainder * (0.65 + 0.20 * rotation)
    to_zero = remainder - to_short
    bins["60-89"] += to_6089
    bins["1-59"] += to_short
    bins["0"] += to_zero
    bins = write_bins(row, bins)
    appear = 1.0 - bins["0"]
    p60 = bins["60-89"] + bins["90"]
    start = row.get("start_probability")
    start = appear if not _finite(start) else min(appear, max(float(start) * (appear / max(row.get("appearance_probability") or appear, EPS)), p60))
    row["appearance_probability"] = appear
    row["start_probability"] = min(appear, max(start, p60))
    row["sixty_minute_probability"] = p60
    row["expected_minutes"] = expected_minutes_from_bins(bins, row)
    row["p_appear"] = appear
    row["p_start"] = row["start_probability"]
    row["p_60+"] = p60
    return finalize_minutes_contract(row)
