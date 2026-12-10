"""Fail-closed, per-horizon research acceptance; never enables publishing."""
from math import isfinite

HORIZONS = (1, 3, 5, 6, 8, 10)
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


COMPONENTS = {
    "team_goals": "team", "clean_sheet": "team", "fdr": "team",
    "xmins": "player", "xg": "player", "xa": "player", "defcon": "player",
    "bps": "player", "xpts": "player", "captaincy": "decision",
    "transfers": "decision", "wildcard": "decision", "free_hit": "decision",
}


def component_decisions(reports):
    """Audited component eligibility; never edits registry or enables publishing.

    A report is one component and frozen candidate/benchmark identity, with
    per-horizon pooled evidence and individual season reports. Season-level
    gates must pass in a strict majority of the SAME seasons across all horizons.
    Pooled evidence must pass every horizon. Missing/reconstructed-only evidence
    cannot be promoted. A legitimate benchmark loss is not an exception.
    """
    gates = {"team": team_gate, "player": player_gate, "decision": decision_gate}
    decisions = {}
    for component, entry in reports.items():
        if component not in COMPONENTS:
            raise ValueError("Unrecognized component")
        identity = entry.get("candidate_id")
        incumbent = entry.get("incumbent_id")
        gate = gates[COMPONENTS[component]]
        folds = entry.get("horizons",{})
        valid = (isinstance(identity,str) and bool(identity.strip())
                 and isinstance(incumbent,str) and bool(incumbent.strip()) and identity!=incumbent
                 and set(folds)=={str(h) for h in HORIZONS})
        def passes(row):
            if not isinstance(row,dict):
                return False
            if (row.get("candidate_id")!=identity or row.get("incumbent_id")!=incumbent
                    or row.get("evidence_class")!="authenticated_deadline_snapshot"
                    or row.get("complete_horizons_only") is not True
                    or row.get("block_bootstrap") is not True
                    or row.get("last5_baseline_beaten") is not True or not gate(row)):
                return False
            if component=="xmins":
                return (_at_most(row,"p60_brier_delta",0) and _at_most(row,"state_logloss_delta",0)
                        and _at_most(row,"downstream_xpts_mae_delta",0))
            if component in ("fdr","team_goals","clean_sheet"):
                return (_at_most(row,"calibration_ece_delta",0)
                        and _at_most(row,"wdl_logloss_delta",0) and _at_most(row,"wdl_brier_delta",0))
            if component=="xpts":
                return _at_least(row,"top_n_hit_rate_delta",0)
            return True
        horizon_results={}
        winning=None
        season_set=None
        for h in HORIZONS:
            f=folds.get(str(h),{}) if valid else {}
            seasons=f.get("seasons",{})
            if not isinstance(seasons,dict):
                seasons={}
            names=set(seasons)
            if season_set is None:
                season_set=names
            elif names!=season_set:
                valid=False
            ok={s for s,r in seasons.items() if passes(r)}
            winning=ok if winning is None else winning&ok
            horizon_results[str(h)]=dict(pooled_pass=passes(f.get("pooled")),
                                           season_passes={s:s in ok for s in sorted(names)})
        season_set=season_set or set()
        eligible=(valid and len(season_set)>=3 and len(winning or set())>len(season_set)/2
                  and all(r["pooled_pass"] for r in horizon_results.values()))
        decisions[component]=dict(candidate_id=identity,incumbent_id=incumbent,
            eligible_for_manual_review=bool(eligible),horizons=horizon_results,
            seasons_passing_every_horizon=sorted(winning or set()))
    return dict(components=decisions,production_release_enabled=False,automatic_promotion=False)
