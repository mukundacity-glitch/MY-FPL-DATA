"""Live projected effective ownership and rank-aware captaincy.

Settled-cohort EO remains in effective_ownership.aggregate. This module
extends the hub to a pre-deadline projection. When an observed FPL rank-tier
sample is supplied (Top 10k / Top 100k), that sample is used. When the hub is
offline or no sample is present, a calibrated ownership curve is used.
"""
from math import isfinite

TIERS = ("top_10k", "top_100k", "overall")


def _finite(value):
    return type(value) in (int, float) and isfinite(value)


def ownership_curve_eo(ownership_percent, start_share, captaincy_percent):
    """Fallback EO from official ownership, start share and captaincy."""
    owned = min(100.0, max(0.0, float(ownership_percent)))
    start = min(1.0, max(0.0, float(start_share)))
    # Popular players are captained more often than a flat ownership share.
    curve = owned * (0.85 + 0.30 * (owned / 100.0))
    return curve * start + float(captaincy_percent)


def _sample_index(samples):
    if not samples:
        return None
    tier = samples.get("tier")
    players = samples.get("players")
    if tier not in TIERS or not isinstance(players, list) or not players:
        raise ValueError("Invalid rank-tier ownership sample")
    index = {}
    for row in players:
        pid = row["player_id"]
        eo = row.get("effective_ownership_percent", row.get("eo"))
        if type(pid) is not int or pid < 1 or not _finite(eo) or eo < 0:
            raise ValueError("Invalid rank-tier player row")
        index[pid] = float(eo)
    return dict(tier=tier, players=index, sample_size=samples.get("sample_size"),
                observed_at=samples.get("observed_at"),
                scope="observed_rank_tier_sample")


def project_effective_ownership(roster, weekly, gameweek, samples=None):
    observed = _sample_index(samples) if samples else None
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
        if observed and pid in observed["players"]:
            eo = observed["players"][pid]
            scope = observed["scope"]
            source = observed["tier"]
        else:
            eo = ownership_curve_eo(ownership, start, cap[pid])
            scope = "ownership_curve_fallback"
            source = "overall_ownership_curve"
        item = dict(by_id[pid], projected_captaincy_percent=cap[pid],
                    projected_effective_ownership_percent=eo,
                    scope=scope, eo_source=source)
        out.append(item)
    for row in rows:
        if not row["decision_ready"]:
            out.append(row)
    out.sort(key=lambda r: r["player_id"])
    return dict(gameweek=gameweek,
                scope="observed_rank_tier" if observed else "projected_live_eo",
                fallback="ownership_curve" if not observed else None,
                note=("Observed rank-tier EO sample." if observed else
                      "No rank-tier sample; ownership-curve fallback. Not settled-cohort EO."),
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
