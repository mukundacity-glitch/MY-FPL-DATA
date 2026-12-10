"""Fail-closed, per-horizon research acceptance; never enables publishing."""
from math import isfinite

HORIZONS = (1, 3, 5, 6, 8)
POSITIONS = ("GK", "DEF", "MID", "FWD")


def _num(report, key):
    v = report.get(key)
    return v if type(v) in (int, float) and isfinite(v) else None


def _at_least(report, key, minimum):
    v = _num(report, key)
    return v is not None and v >= minimum


def _at_most(report, key, maximum):
    v = _num(report, key)
    return v is not None and v <= maximum


def _count(report, key, minimum):
    v = report.get(key)
    return type(v) is int and v >= minimum


def _common(report):
    return (isinstance(report, dict)
            and report.get("coverage_complete") is True
            and report.get("point_in_time_verified") is True
            and _count(report, "gameweeks", 10)
            and _num(report, "paired_ci_lower") is not None
            and report["paired_ci_lower"] > 0)


def team_gate(report):
    return (_common(report)
            and _count(report, "matched_fixtures", 100)
            and _at_least(report, "relative_cs_logloss_gain", .01)
            and _at_most(report, "cs_brier_delta", 0)
            and _at_most(report, "goal_rmse_delta", .02))


def player_gate(report):
    if not (_common(report)
            and _count(report, "matched_player_gameweeks", 1000)
            and _at_least(report, "relative_mae_gain", .01)
            and _at_most(report, "rmse_delta", 0)):
        return False
    positions = report.get("positions")
    return (isinstance(positions, dict) and set(positions) == set(POSITIONS)
            and all(isinstance(p, dict) and _count(p, "matched", 100)
                    and _at_most(p, "mae_delta", 0)
                    for p in positions.values()))


def decision_gate(report):
    return (_common(report)
            and _count(report, "matched_decisions", 100)
            and _at_least(report, "net_points_gain_per_gameweek", 1)
            and report.get("all_squad_constraints_passed") is True
            and report.get("same_starting_states") is True
            and report.get("transfer_hits_included") is True)


def evaluate_horizons(reports):
    """Require exactly all fixed horizons for each model family; no pooling."""
    gates = {"team": team_gate, "player": player_gate, "decision": decision_gate}
    results = {}
    for family, gate in gates.items():
        by_horizon = reports.get(family) if isinstance(reports, dict) else None
        identity = by_horizon.get("candidate_id") if isinstance(by_horizon, dict) else None
        folds = by_horizon.get("horizons") if isinstance(by_horizon, dict) else None
        valid = (isinstance(identity, str) and bool(identity.strip())
                 and isinstance(folds, dict) and set(folds) == {str(h) for h in HORIZONS})
        results[family] = {str(h): bool(valid and isinstance(folds[str(h)], dict)
                                      and folds[str(h)].get("candidate_id") == identity
                                      and gate(folds[str(h)])) for h in HORIZONS}
    return {"gates": results,
            "benchmark_passed": all(all(v.values()) for v in results.values()),
            "production_release_enabled": False}
