"""Live projected effective ownership and rank-aware captaincy.

Settled-cohort EO remains in effective_ownership.aggregate. This module
extends the hub to a pre-deadline projection from official overall ownership
and published start/xPts fields. It is labeled projected, not observed.
"""
from math import isfinite


def _finite(value):
    return type(value) in (int, float) and isfinite(value)


def project_effective_ownership(roster, weekly, gameweek):
    own = {r["player_id"]: r["ownership_percent"] for r in roster}
    rows = []
    captain_mass = []
    for row in weekly:
        if row["gameweek"] != gameweek:
            continue
        pid = row["player_id"]
        if pid not in own or not _finite(own[pid]) or not 0 <= own[pid] <= 100:
            raise ValueError("Invalid official overall ownership")
        start = row.get("start_any_probability", row.get("start_probability"))
        xpts = row.get("analytical_xpts")
        ready = row.get("decision_ready") is not False and row.get("coverage") != "pending"
        if not ready or not _finite(start) or not _finite(xpts):
            rows.append(dict(player_id=pid, gameweek=gameweek, coverage=row.get("coverage"),
                             overall_ownership_percent=own[pid],
                             projected_start_share=None, projected_captaincy_percent=None,
                             projected_effective_ownership_percent=None,
                             decision_ready=False))
            continue
        start = min(1.0, max(0.0, float(start)))
        captain_mass.append((pid, max(0.0, float(xpts)) * start, own[pid], start, float(xpts)))
        rows.append(dict(player_id=pid, gameweek=gameweek, coverage=row.get("coverage"),
                         overall_ownership_percent=own[pid], projected_start_share=start,
                         expected_points=float(xpts), decision_ready=True))
    total = sum(mass for _, mass, *_ in captain_mass) or 1.0
    cap = {pid: 100.0 * mass / total for pid, mass, *_ in captain_mass}
    out = []
    by_id = {r["player_id"]: r for r in rows}
    for pid, mass, ownership, start, xpts in captain_mass:
        # EO ≈ selected% * P(start) + captaincy%. Bench cameos are ignored.
        eo = ownership * start + cap[pid]
        item = dict(by_id[pid], projected_captaincy_percent=cap[pid],
                    projected_effective_ownership_percent=eo,
                    scope="projected_from_overall_ownership_not_field_sample")
        out.append(item)
    for row in rows:
        if not row["decision_ready"]:
            out.append(row)
    out.sort(key=lambda r: r["player_id"])
    return dict(gameweek=gameweek, scope="projected_live_eo",
                note="Projected EO is not settled-cohort EO and is not overall ownership.",
                players=out)


def rank_aware_captaincy(eo_table, *, mode="climb", field_eo=None):
    """Rank captains for protect (high EO) or climb (differential) objectives."""
    if mode not in ("climb", "protect", "neutral"):
        raise ValueError("Unknown rank mode")
    ranked = []
    for row in eo_table["players"]:
        if not row.get("decision_ready"):
            continue
        xpts = row["expected_points"]
        eo = row["projected_effective_ownership_percent"] if field_eo is None else field_eo.get(
            row["player_id"], row["projected_effective_ownership_percent"])
        if mode == "protect":
            score = xpts - 0.02 * max(0.0, 50.0 - eo)
        elif mode == "climb":
            score = xpts + 0.03 * max(0.0, 40.0 - eo)
        else:
            score = xpts
        ranked.append(dict(player_id=row["player_id"], expected_points=xpts,
                           projected_effective_ownership_percent=eo,
                           rank_score=score, mode=mode))
    ranked.sort(key=lambda r: (-r["rank_score"], -r["expected_points"], r["player_id"]))
    for i, row in enumerate(ranked, 1):
        row["rank"] = i
    differentials = [r for r in ranked if r["projected_effective_ownership_percent"] < 15]
    return dict(mode=mode, captains=ranked[:20], differentials=differentials[:20],
                scope="rank_aware_captaincy_from_projected_eo")
