"""Publish coherent minutes, outcome distributions and hub decision views."""
from collections import defaultdict
from math import prod

from ..decision_engine.chip_planner import score_chips
from ..decision_engine.live_ownership import project_effective_ownership, rank_aware_captaincy
from ..player_math.minutes_coherence import apply_to_fixture_row, minutes_ok, ordering_ok
from ..player_math.outcome_distribution import attach_fixture_distribution, gameweek_distribution

DIST_FIELDS = ("points_mean", "points_variance", "points_std", "p10_points", "p25_points",
               "p50_points", "p75_points", "p90_points", "p_10plus", "p_15plus")


def _clear_distribution(row, status):
    for key in DIST_FIELDS:
        row[key] = None
    row["distribution_status"] = status


def _write_distribution(row, summary, status):
    row["points_mean"] = summary["mean"]
    row["points_variance"] = summary["variance"]
    row["points_std"] = summary["std"]
    row["p10_points"] = summary["p10_points"]
    row["p25_points"] = summary["p25_points"]
    row["p50_points"] = summary["p50_points"]
    row["p75_points"] = summary["p75_points"]
    row["p90_points"] = summary["p90_points"]
    row["p_10plus"] = summary["p_10plus"]
    row["p_15plus"] = summary["p_15plus"]
    row["distribution_status"] = status


def enrich_fixture_rows(rows):
    blocked = []
    for row in rows:
        apply_to_fixture_row(row)
        attach_fixture_distribution(row)
        if not row.get("decision_ready"):
            blocked.append(dict(player_id=row.get("player_id"), fixture_id=row.get("fixture_id"),
                                reason=row.get("incoherent_reason")))
    return blocked


def enrich_weekly_rows(weekly, fixtures):
    grouped = defaultdict(list)
    for row in fixtures:
        grouped[row["player_id"], row["gameweek"]].append(row)
    blank_summary = gameweek_distribution([])
    for row in weekly:
        parts = grouped.get((row["player_id"], row["gameweek"]), [])
        pending = row.get("coverage") == "pending"
        blank = row.get("coverage") == "blank"
        if pending:
            row.update(appearance_any_probability=None, sixty_any_probability=None,
                       decision_ready=False, minutes_coherent=False)
            _clear_distribution(row, "unavailable")
            continue
        if blank or not parts:
            row.update(appearance_any_probability=0.0, sixty_any_probability=0.0,
                       start_any_probability=0.0, expected_minutes=0.0,
                       decision_ready=True, minutes_coherent=True)
            _write_distribution(row, blank_summary, "blank")
            continue
        ready = all(p.get("decision_ready") for p in parts)
        row["decision_ready"] = ready
        row["minutes_coherent"] = bool(ready and all(p.get("minutes_coherent") for p in parts))
        if not ready:
            row.update(appearance_any_probability=None, sixty_any_probability=None,
                       start_any_probability=None, expected_minutes=None,
                       analytical_xpts=None, gameweek_expected_points=None)
            _clear_distribution(row, "blocked_incoherent")
            continue
        row["appearance_any_probability"] = 1 - prod(1 - float(p["appearance_probability"]) for p in parts)
        row["sixty_any_probability"] = 1 - prod(1 - float(p["sixty_minute_probability"]) for p in parts)
        row["start_any_probability"] = 1 - prod(1 - float(p["start_probability"]) for p in parts)
        row["expected_minutes"] = sum(float(p["expected_minutes"]) for p in parts)
        points = [p.get("analytical_xpts", p.get("fixture_expected_points")) for p in parts]
        if all(v is not None for v in points):
            row["analytical_xpts"] = sum(float(v) for v in points)
            row["gameweek_expected_points"] = row["analytical_xpts"]
            goals = [p.get("expected_goals") for p in parts]
            assists = [p.get("expected_assists") for p in parts]
            if all(v is not None for v in goals):
                row["expected_goals"] = sum(float(v) for v in goals)
            if all(v is not None for v in assists):
                row["expected_assists"] = sum(float(v) for v in assists)
        _write_distribution(row, gameweek_distribution(parts), "model_implied_uncalibrated")
    return weekly


def _refresh_horizon(doc):
    start = doc["metadata"]["start_gameweek"]
    weekly = {(r["player_id"], r["gameweek"]): r for r in doc["tables"]["player_gameweek"]}
    horizons = doc["tables"].get("player_horizon") or []
    windows = ((1, "final_gameweek_xpts"), (3, "next_3_xpts"), (5, "next_5_xpts"),
               (6, "next_6_xpts"), (8, "next_8_xpts"), (10, "next_10_xpts"))
    for row in horizons:
        pid = row["player_id"]
        for n, key in windows:
            if key not in row:
                continue
            values = []
            complete = True
            for gw in range(start, min(39, start + n)):
                item = weekly.get((pid, gw))
                if item is None or item.get("coverage") == "pending" or item.get("analytical_xpts") is None:
                    complete = False
                    break
                values.append(float(item["analytical_xpts"]))
            row[key] = sum(values) if complete else None
    return horizons


def hub_decisions(doc):
    start = doc["metadata"]["start_gameweek"]
    weekly = doc["tables"]["player_gameweek"]
    roster = doc["roster"]
    decisions = doc.setdefault("decisions", None)
    if decisions is None:
        decisions = {}
        doc["decisions"] = decisions
    lineups = decisions.get("plans") or []
    generic = [p for p in lineups if p.get("decision") == "fixed_squad_lineup_only"]
    squad = None
    draft = decisions.get("generic_free_hit_draft") or {}
    if draft.get("squad"):
        squad = [r["id"] for r in draft["squad"]]
    decisions["chip_timing"] = score_chips(weekly=weekly, start_gameweek=start,
                                           squad=squad, lineups=generic)
    eo = project_effective_ownership(roster, weekly, start,
                                     samples=doc.get("rank_tier_sample"))
    decisions["projected_effective_ownership"] = eo
    decisions["rank_aware_captaincy"] = {
        "climb": rank_aware_captaincy(eo, mode="climb"),
        "protect": rank_aware_captaincy(eo, mode="protect"),
        "neutral": rank_aware_captaincy(eo, mode="neutral"),
    }
    decisions["personal_transfers"] = dict(
        status="requires_manager_state",
        personalized=True,
        required_inputs=["squad", "selling_prices", "bank_tenths", "free_transfers",
                         "chips_available"],
        planner="fpl_vortex_core.decision_engine.transfer_planner.plan_transfers")
    return decisions


def enrich_edition(doc):
    fixtures = doc["tables"]["player_fixture"]
    blocked = enrich_fixture_rows(fixtures)
    enrich_weekly_rows(doc["tables"]["player_gameweek"], fixtures)
    _refresh_horizon(doc)
    hub_decisions(doc)
    doc.setdefault("metadata", {})["minutes_coherence"] = dict(
        contract="0 <= p60 <= p_start <= p_appear <= 1",
        blocked_rows=blocked, blocked_count=len(blocked))
    doc["metadata"]["distribution_status"] = "model_implied_uncalibrated"
    doc["metadata"]["freshness_policy"] = dict(
        fresh_max_age_hours=12, retain_last_verified_until_deadline=True,
        stale_code="STALE_EDITION")
    return doc


def assert_published_coherence(rows):
    for row in rows:
        if row.get("decision_ready") is False:
            continue
        if row.get("appearance_probability") is None:
            continue
        if not ordering_ok(row["appearance_probability"], row["start_probability"],
                           row["sixty_minute_probability"]):
            raise ValueError("Published minutes probability ordering")
        if not minutes_ok(row["appearance_probability"], row["sixty_minute_probability"],
                          row["expected_minutes"]):
            raise ValueError("Published expected minutes outside coherent support")
    return True
