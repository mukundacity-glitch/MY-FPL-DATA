import copy
import unittest
from fpl_vortex_core.benchmark.promotion import (
    HORIZONS, POSITIONS, team_gate, player_gate, decision_gate, evaluate_horizons,
)


def common():
    return dict(coverage_complete=True, point_in_time_verified=True,
                gameweeks=10, paired_ci_lower=.001, candidate_id="fixed-v1")


def team():
    return dict(common(), matched_fixtures=100, relative_cs_logloss_gain=.01,
                cs_brier_delta=0, goal_rmse_delta=.02)


def player():
    return dict(common(), matched_player_gameweeks=1000, relative_mae_gain=.01,
                rmse_delta=0, positions={p: dict(matched=100, mae_delta=0) for p in POSITIONS})


def decision():
    return dict(common(), matched_decisions=100, net_points_gain_per_gameweek=1,
                all_squad_constraints_passed=True, same_starting_states=True,
                transfer_hits_included=True)


def report():
    return {family: dict(candidate_id="fixed-v1", horizons={str(h): f() for h in HORIZONS})
            for family, f in (("team", team), ("player", player), ("decision", decision))}


class PromotionTests(unittest.TestCase):
    def test_existing_team_gate(self):
        self.assertTrue(team_gate(team()))
        self.assertFalse(team_gate(dict(team(), coverage_complete=False)))

    def test_nonfinite_and_boolean_rejected(self):
        for v in (float("inf"), float("nan"), True, "1", None):
            self.assertFalse(team_gate(dict(team(), relative_cs_logloss_gain=v)))
        self.assertFalse(team_gate(dict(team(), matched_fixtures=100.0)))

    def test_missing_report_fails_closed(self):
        for gate in (team_gate, player_gate, decision_gate):
            self.assertFalse(gate({}))
            self.assertFalse(gate(None))

    def test_player_coverage_and_position_regression(self):
        self.assertTrue(player_gate(player()))
        p = player()
        p["positions"]["GK"]["mae_delta"] = .01
        self.assertFalse(player_gate(p))
        p = player()
        del p["positions"]["MID"]
        self.assertFalse(player_gate(p))
        self.assertFalse(player_gate(dict(player(), gameweeks=5)))

    def test_decision_hits_and_constraint_failures(self):
        self.assertTrue(decision_gate(decision()))
        for k in ("all_squad_constraints_passed", "same_starting_states", "transfer_hits_included"):
            self.assertFalse(decision_gate(dict(decision(), **{k: False})))

    def test_positive_ci_required(self):
        for f, gate in ((team, team_gate), (player, player_gate), (decision, decision_gate)):
            self.assertFalse(gate(dict(f(), paired_ci_lower=0)))

    def test_all_horizons_and_candidate_identity(self):
        r = report()
        result = evaluate_horizons(r)
        self.assertTrue(result["benchmark_passed"])
        self.assertFalse(result["production_release_enabled"])
        for bad in (None, {}, {"team": {}}):
            self.assertFalse(evaluate_horizons(bad)["benchmark_passed"])
        missing = copy.deepcopy(r)
        del missing["player"]["horizons"]["8"]
        self.assertFalse(evaluate_horizons(missing)["benchmark_passed"])
        mixed = copy.deepcopy(r)
        mixed["decision"]["horizons"]["3"]["candidate_id"] = "other"
        self.assertFalse(evaluate_horizons(mixed)["benchmark_passed"])

    def test_every_horizon_must_pass(self):
        r = report()
        r["team"]["horizons"]["6"]["point_in_time_verified"] = False
        self.assertFalse(evaluate_horizons(r)["benchmark_passed"])


if __name__ == "__main__":
    unittest.main()
