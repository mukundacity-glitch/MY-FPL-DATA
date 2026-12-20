"""Coupled research estimates for 10+ and 15+ points in one fixture."""
from math import fsum
from types import MappingProxyType

from .haul_tail import capped_normalize, _linear_risks, _validated_cohort

EMPIRICAL_PRIOR = 6.0
EMPIRICAL_HALF_LIFE = 4.0
SELECTED_MODEL_SHARE = 0.75


def empirical_tails(history_by_player, prior, target_gameweek):
    """Return pooled rates and weighted individual rates at both thresholds."""
    rates = {
        cutoff: sum(s["total_points"] >= cutoff for _, s in prior) / len(prior)
        for cutoff in (10, 15)
    }
    tails = {10: {}, 15: {}}
    for pid, history in history_by_player.items():
        weights = [2.0 ** (-(target_gameweek - gw - 1) / EMPIRICAL_HALF_LIFE) for gw, _ in history]
        denominator = EMPIRICAL_PRIOR + fsum(weights)
        for cutoff, rate in rates.items():
            hits = fsum(
                weight for weight, (_, row) in zip(weights, history, strict=True)
                if row["total_points"] >= cutoff
            )
            tails[cutoff][pid] = (EMPIRICAL_PRIOR * rate + hits) / denominator
    return rates, tails


def _components(history_by_player, target_gameweek, single_fixture_round):
    ids, prior = _validated_cohort(history_by_player, target_gameweek, single_fixture_round)
    rates, empirical = empirical_tails(history_by_player, prior, target_gameweek)
    risk = _linear_risks(history_by_player, ids, prior, target_gameweek)
    return rates, empirical, risk


def _ladder(rates, empirical, risk, model_share):
    caps = dict.fromkeys(risk, 1.0)
    modeled10 = capped_normalize(risk, caps, rates[10])
    haul10 = {
        pid: (1.0 - model_share) * empirical[10][pid] + model_share * modeled10[pid]
        for pid in risk
    }
    haul15 = capped_normalize(risk, haul10, rates[15])
    return haul10, haul15


def candidate_haul_probabilities(history_by_player, target_gameweek, *, single_fixture_round):
    """Estimate both thresholds on one complete pre-deadline research cohort.

    Each input row must be a settled single-fixture observation. Callers resolve
    fixture attribution, valid prior appearances, and the full cohort before
    calculation. Absences must be verified zero-minute outcomes. Missing rows
    must be omitted. Output maps player IDs to immutable probability mappings.
    """
    inputs = _components(history_by_player, target_gameweek, single_fixture_round)
    haul10, haul15 = _ladder(*inputs, SELECTED_MODEL_SHARE)
    return MappingProxyType({
        pid: MappingProxyType({"haul_10_probability": haul10[pid], "haul_15_probability": haul15[pid]})
        for pid in haul10
    })
