"""Publish coherent minutes, outcome distributions and hub decision views."""
from collections import defaultdict
from math import prod
from pathlib import Path

from ..decision_engine.chip_planner import score_chips
from ..decision_engine.live_ownership import project_effective_ownership, rank_aware_captaincy
from ..player_math.attack_allocation import reallocate_team_attack
from ..player_math.availability_pipeline import apply_availability_pipeline
from ..player_math.congestion import (
    fixture_congestion_index, load_external_schedule, role_rotation_weight)
from ..player_math.minutes_bins import (
    apply_congestion_shift, attach_minutes_bins, bins_coherent, bins_from_flat, clear_bins,
    finalize_minutes_contract)
from ..player_math.minutes_coherence import apply_to_fixture_row, minutes_ok, ordering_ok
from ..player_math.outcome_distribution import attach_fixture_distribution, gameweek_distribution
from ..player_math.points_reconcile import reconcile_from_minutes_bins, refresh_component_totals
from ..player_math.price_change import apply_price_signals
from ..player_math.set_piece_roles import apply_roles_to_roster, load_overrides, reallocate_penalty_xg
from ..player_math.match_bps import apply_fixture_bonus
from ..player_math.shrinkage_calibration import calibration_plan
from ..player_math.tail_risk import apply_tail_risks
from ..team_math.availability_impact import (
    apply_availability_to_team_lambdas, rebuild_defence_from_lambdas)
from ..team_math.dixon_coles import apply_to_team_table, rescale_player_clean_sheets
from ..decision_engine.scenarios import build_scenarios

DIST_FIELDS = ("points_mean", "points_variance", "points_std", "p10_points", "p25_points",
               "p50_points", "p75_points", "p90_points", "p_10plus", "p_15plus")
CONGESTION_FIELDS = ("congestion_factor", "rest_days", "congestion_flags", "congestion_severity")
REPO_ROOT = Path(__file__).resolve().parents[4]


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


def _copy_player_context(row, roster_by_id):
    player = roster_by_id.get(row.get("player_id")) or {}
    for key in ("status", "chance_of_playing_next_round", "position",
                "set_piece_role", "penalty_order", "corner_fk_order",
                "news", "yellow_cards", "first_name", "second_name"):
        if key in player and row.get(key) is None:
            row[key] = player[key]
        elif key in player and key != "position":
            row.setdefault(key, player[key])
    if player.get("position") and not row.get("position"):
        row["position"] = player["position"]
    if player.get("team_id") and not row.get("team_id"):
        row["team_id"] = player["team_id"]


def enrich_fixture_rows(rows, *, congestion_index=None, roster=None):
    blocked = []
    roster_by_id = {p["player_id"]: p for p in roster or []}
    for row in rows:
        original = dict(row)
        _copy_player_context(row, roster_by_id)
        apply_to_fixture_row(row)
        if not row.get("decision_ready"):
            clear_bins(row)
            attach_fixture_distribution(row)
            blocked.append(dict(player_id=row.get("player_id"), fixture_id=row.get("fixture_id"),
                                reason=row.get("incoherent_reason")))
            continue
        attach_minutes_bins(row)
        context = None
        if congestion_index is not None:
            context = congestion_index.get((row.get("team_id"), row.get("fixture_id")))
        if context:
            context = dict(context)
            if context.get("rest_days") is None and row.get("fixture_rest_days") is not None:
                rest = float(row["fixture_rest_days"])
                flags = list(context.get("congestion_flags") or [])
                severity = float(context.get("severity") or 0.0)
                if rest <= 3.0 and "short_rest" not in flags:
                    flags.append("short_rest")
                    severity = min(0.85, severity + 0.34)
                elif rest < 6.0 and "tight_rest" not in flags:
                    flags.append("tight_rest")
                    severity = min(0.85, severity + 0.14)
                context.update(rest_days=rest, congestion_flags=flags, severity=severity,
                               congestion_factor=max(0.55, 1.0 - severity))
            row["rest_days"] = context.get("rest_days")
            row["congestion_factor"] = context.get("congestion_factor")
            row["congestion_flags"] = list(context.get("congestion_flags") or [])
            row["congestion_severity"] = context.get("severity")
            shift = dict(context, role_rotation_weight=role_rotation_weight(row.get("position"), row))
            apply_congestion_shift(row, shift)
        else:
            row.setdefault("rest_days", row.get("fixture_rest_days"))
            row.setdefault("congestion_factor", 1.0)
            row.setdefault("congestion_flags", ["congestion_context_unavailable"])
            row.setdefault("congestion_severity", 0.0)
        reconcile_from_minutes_bins(row, original)
        finalize_minutes_contract(row)
        attach_fixture_distribution(row)
        if not row.get("decision_ready"):
            blocked.append(dict(player_id=row.get("player_id"), fixture_id=row.get("fixture_id"),
                                reason=row.get("incoherent_reason")))
    return blocked


def _weekly_bins(parts):
    if not parts:
        return {"0": 1.0, "1-59": 0.0, "60-89": 0.0, "90": 0.0}
    bins = {"0": 0.0, "1-59": 0.0, "60-89": 0.0, "90": 0.0}
    used = 0
    for part in parts:
        item = bins_from_flat(part)
        if item is None:
            return None
        for key in bins:
            bins[key] += item[key]
        used += 1
    if used == 0:
        return None
    return {key: bins[key] / used for key in bins}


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
            clear_bins(row)
            for key in CONGESTION_FIELDS:
                row[key] = None
            _clear_distribution(row, "unavailable")
            continue
        if blank or not parts:
            row.update(appearance_any_probability=0.0, sixty_any_probability=0.0,
                       start_any_probability=0.0, expected_minutes=0.0,
                       decision_ready=True, minutes_coherent=True,
                       congestion_factor=1.0, rest_days=None, congestion_flags=[],
                       congestion_severity=0.0)
            attach_minutes_bins(row)
            _write_distribution(row, blank_summary, "blank")
            continue
        ready = all(p.get("decision_ready") for p in parts)
        row["decision_ready"] = ready
        row["minutes_coherent"] = bool(ready and all(p.get("minutes_coherent") for p in parts))
        if not ready:
            row.update(appearance_any_probability=None, sixty_any_probability=None,
                       start_any_probability=None, expected_minutes=None,
                       analytical_xpts=None, gameweek_expected_points=None)
            clear_bins(row)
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
        bins = _weekly_bins(parts)
        if bins is None:
            clear_bins(row)
        else:
            row["minutes_bins"] = bins
            row["p_min_0"] = bins["0"]
            row["p_min_1_59"] = bins["1-59"]
            row["p_min_60_89"] = bins["60-89"]
            row["p_min_90"] = bins["90"]
            row["minutes_bins_scope"] = "single_fixture" if len(parts) == 1 else "mean_fixture_bins"
        first = parts[0]
        row["congestion_factor"] = first.get("congestion_factor")
        row["rest_days"] = first.get("rest_days")
        row["congestion_flags"] = first.get("congestion_flags")
        row["congestion_severity"] = first.get("congestion_severity")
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


def enrich_edition(doc, *, root=None):
    root = Path(root) if root is not None else REPO_ROOT
    roster = doc.get("roster") or []
    overrides = load_overrides(root=root)
    apply_roles_to_roster(roster, overrides)
    apply_price_signals(roster)
    fixtures = doc["tables"]["player_fixture"]
    apply_availability_pipeline(doc, collect_news=bool(doc.get("teams")))
    reallocate_penalty_xg(fixtures, roster)
    schedule = load_external_schedule(root=root)
    congestion_index = fixture_congestion_index(doc["tables"].get("team_fixture") or [], schedule)
    blocked = enrich_fixture_rows(fixtures, congestion_index=congestion_index, roster=roster)
    availability_diag = apply_availability_to_team_lambdas(
        doc["tables"].get("team_fixture") or [], fixtures, roster)
    attack_diag = reallocate_team_attack(fixtures, doc["tables"].get("team_fixture") or [])
    rebuild_defence_from_lambdas(fixtures)
    apply_to_team_table(doc["tables"].get("team_fixture") or [])
    rescale_player_clean_sheets(fixtures, doc["tables"].get("team_fixture") or [])
    bonus_diag = apply_fixture_bonus(fixtures)
    apply_tail_risks(fixtures, roster, doc.get("player_history") or [],
                     season=doc.get("metadata", {}).get("season"),
                     gameweek=doc.get("metadata", {}).get("start_gameweek"))
    for row in fixtures:
        if row.get("decision_ready"):
            refresh_component_totals(row)
            attach_fixture_distribution(row)
        else:
            attach_fixture_distribution(row)
    enrich_weekly_rows(doc["tables"]["player_gameweek"], fixtures)
    assert_published_coherence(fixtures)
    by_player = {p["player_id"]: p for p in roster}
    for row in doc["tables"]["player_gameweek"]:
        player = by_player.get(row["player_id"]) or {}
        for key in ("price_change_signal", "price_change_band", "price_change_status",
                    "set_piece_role", "penalty_order", "corner_fk_order",
                    "direct_freekick_order", "net_transfers_event",
                    "news", "yellow_cards"):
            if key in player:
                row[key] = player[key]
    _refresh_horizon(doc)
    hub_decisions(doc)
    doc.setdefault("metadata", {})["minutes_coherence"] = dict(
        contract="0 <= p60 <= p_start <= p_appear <= 1",
        blocked_rows=blocked, blocked_count=len(blocked))
    doc["metadata"]["minutes_bins_contract"] = (
        "p_min_0 = 1 - p_appear; p_min_1_59 = p_appear - p_60+; "
        "p_min_60_89 + p_min_90 = p_60+")
    doc["metadata"]["distribution_status"] = "model_implied_uncalibrated"
    doc["metadata"]["congestion_schedule"] = dict(
        status=schedule.get("status"), match_count=len(schedule.get("matches") or []),
        international_break_count=len(schedule.get("international_breaks") or []),
        source=schedule.get("source"))
    doc["metadata"]["set_piece_overrides"] = dict(
        status=overrides.get("status"), count=len(overrides.get("overrides") or []))
    doc["metadata"]["freshness_policy"] = dict(
        fresh_max_age_hours=12, retain_last_verified_until_deadline=True,
        retain_last_verified_after_deadline=True, default_allow_retain=True,
        stale_code="STALE_EDITION")
    doc["metadata"]["dixon_coles"] = dict(applied=True, rho=-0.08,
                                          home_away_splits=True)
    doc["metadata"]["match_bps"] = dict(fixtures=len(bonus_diag),
                                        zero_sum_target=6.0,
                                        method="probability_weighted_expected_bonus",
                                        diagnostics=bonus_diag[:12])
    doc["metadata"]["availability_impact"] = dict(
        fixtures=len(availability_diag), diagnostics=availability_diag[:12])
    doc["metadata"]["attack_allocation"] = dict(
        teams=len(attack_diag), diagnostics=attack_diag[:12])
    doc["metadata"]["calibration_plan"] = calibration_plan({})
    try:
        doc["scenarios"] = build_scenarios(doc, pilots=3000, keep=20)
    except Exception as exc:
        doc["scenarios"] = dict(schema="fpl_data_scenarios_v1", status="unavailable",
                                reason=str(exc))
        doc["metadata"]["scenarios_status"] = "unavailable"
    else:
        doc["metadata"]["scenarios_status"] = "ready"
        doc["metadata"]["scenarios_quality"] = doc["scenarios"].get("quality")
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
        bins = bins_from_flat(row)
        if bins is not None and not bins_coherent(
                bins, row["appearance_probability"], row["sixty_minute_probability"]):
            raise ValueError("Published minutes bins are incoherent")
    return True
