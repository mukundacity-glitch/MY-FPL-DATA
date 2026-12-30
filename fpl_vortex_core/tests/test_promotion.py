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




class ComponentPromotionTests(unittest.TestCase):
    def sample(self):
        from fpl_vortex_core.benchmark.promotion import HORIZONS
        row=dict(player(),candidate_id="fixed-v1",incumbent_id="inc-v1",
                 evidence_class="authenticated_deadline_snapshot",complete_horizons_only=True,
                 block_bootstrap=True,last5_baseline_beaten=True,top_n_hit_rate_delta=.01)
        return {"xpts":dict(candidate_id="fixed-v1",incumbent_id="inc-v1",
                   horizons={str(h):dict(pooled=copy.deepcopy(row),seasons={
                      season:copy.deepcopy(row) for season in ("2022-23","2023-24","2024-25")})
                      for h in HORIZONS})}

    def test_same_majority_and_all_horizons(self):
        from fpl_vortex_core.benchmark.promotion import component_decisions
        r=self.sample()
        def eligible():
            return component_decisions(r)["components"]["xpts"]["eligible_for_manual_review"]
        self.assertTrue(eligible())
        r["xpts"]["horizons"]["1"]["seasons"]["2022-23"]["paired_ci_lower"]=0
        self.assertTrue(eligible())
        r["xpts"]["horizons"]["10"]["seasons"]["2023-24"]["paired_ci_lower"]=0
        self.assertFalse(eligible())
        self.assertFalse(component_decisions(r)["automatic_promotion"])

    def test_reconstruction_missing_horizon_and_truncation_rejected(self):
        from fpl_vortex_core.benchmark.promotion import component_decisions
        for change in ({"evidence_class":"historical_reconstruction"},{"complete_horizons_only":False},
                       {"last5_baseline_beaten":False},{"block_bootstrap":False}):
            r=self.sample()
            r["xpts"]["horizons"]["10"]["pooled"].update(change)
            self.assertFalse(component_decisions(r)["components"]["xpts"]["eligible_for_manual_review"])
        r=self.sample()
        del r["xpts"]["horizons"]["10"]
        self.assertFalse(component_decisions(r)["components"]["xpts"]["eligible_for_manual_review"])


class StatisticalTests(unittest.TestCase):
    def test_moving_blocks_and_calibration(self):
        from fpl_vortex_core.benchmark.metrics import moving_block_ci, calibration, multiclass_scores
        rows={(s,g):[.25,.25] for s in ("2022-23","2023-24") for g in range(1,9)}
        self.assertEqual(moving_block_ci(rows,horizon=3,replicates=100),(.25,.25))
        self.assertIsNone(moving_block_ci(rows,horizon=5,replicates=100))
        del rows["2022-23",2]
        self.assertIsNone(moving_block_ci(rows,horizon=3,replicates=100))
        self.assertEqual(calibration([(0.,0),(1.,1)])["ece"],0.)
        self.assertEqual(multiclass_scores([((1.,0.,0.),0)])["brier"],0.)
        with self.assertRaises(ValueError):
            multiclass_scores([((1.,1.,1.),0)])


if __name__ == "__main__":
    unittest.main()
