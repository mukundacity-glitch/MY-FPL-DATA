import gzip
import json
import unittest
from collections import defaultdict
from pathlib import Path
from statistics import mean

from fpl_vortex_core.player_math.attack_allocation import (
    assist_weight, conversion_factor, reallocate_team_attack)
from fpl_vortex_core.player_math.match_bps import (
    apply_fixture_bonus, expected_bonus_from_probabilities)
from fpl_vortex_core.player_math.outcome_distribution import fixture_pmf, summarize_pmf
from fpl_vortex_core.publishing.hub_enrichment import enrich_edition
from fpl_vortex_core.team_math.availability_impact import (
    apply_availability_to_team_lambdas, team_availability_multipliers)

ROOT = Path(__file__).resolve().parents[2]


def _load_published():
    return json.loads(gzip.decompress(
        (ROOT / "exports/metrics_current/current-predictions.json.gz").read_bytes()))


class ProjectionMathFixTests(unittest.TestCase):
    def test_expected_bonus_uses_rank_probabilities_not_deterministic_awards(self):
        rice = dict(bonus_1_probability=0.0765, bonus_2_probability=0.0925,
                    bonus_3_probability=0.11925)
        item = expected_bonus_from_probabilities(rice)
        self.assertAlmostEqual(item["bonus_points"], 0.619, places=3)
        self.assertAlmostEqual(item["bonus_probability"], 0.28825, places=5)
        rows = []
        ranks = (
            (0.22, 0.18, 0.16), (0.16, 0.15, 0.14), (0.13, 0.13, 0.13),
            (0.10, 0.11, 0.12), (0.08, 0.09, 0.10), (0.07, 0.08, 0.09),
            (0.06, 0.07, 0.08), (0.05, 0.06, 0.07),
        )
        for i, (p1, p2, p3) in enumerate(ranks, 1):
            rows.append(dict(
                player_id=i, fixture_id=9, decision_ready=True, appearance_probability=1.0,
                bonus_1_probability=p1, bonus_2_probability=p2, bonus_3_probability=p3,
                bonus_points=3.0 if i == 1 else 0.0, appearance_points=2.0, goal_points=0.4,
                assist_points=0.2, clean_sheet_points=0.2, goals_conceded_deduction=0.0,
                save_points=0.0, penalty_save_points=0.0, defcon_points=0.1,
                negative_event_deductions=-0.1, analytical_xpts=5.8, fixture_expected_points=5.8))
        diag = apply_fixture_bonus(rows)
        self.assertEqual(len(diag), 1)
        self.assertAlmostEqual(diag[0]["bonus_sum"], 6.0, places=6)
        for row in rows:
            expected = (row["bonus_1_probability"] + 2 * row["bonus_2_probability"]
                        + 3 * row["bonus_3_probability"])
            self.assertAlmostEqual(row["bonus_points"], expected, places=9)
            self.assertLess(row["bonus_points"], 2.5)
            self.assertNotEqual(row["bonus_points"], 3.0)
            self.assertAlmostEqual(row["analytical_xpts"], sum(row[k] for k in (
                "appearance_points", "goal_points", "assist_points", "clean_sheet_points",
                "goals_conceded_deduction", "save_points", "penalty_save_points",
                "defcon_points", "negative_event_deductions", "bonus_points")), places=9)

    def test_high_xa_creator_keeps_assist_share_ahead_of_lower_xa_teammate(self):
        creator = dict(xa_per90=0.26, expected_minutes=80, fpl_assist_per_xa=0.47,
                       assist_conversion_reliability=0.85, corner_fk_order=1)
        teammate = dict(xa_per90=0.24, expected_minutes=79, fpl_assist_per_xa=1.57,
                        assist_conversion_reliability=0.84)
        self.assertGreater(assist_weight(creator), assist_weight(teammate))
        self.assertGreaterEqual(conversion_factor(creator), 0.80)
        self.assertLessEqual(conversion_factor(teammate), 1.20)
        rows = [
            dict(player_id=1, fixture_id=1, team_id=1, decision_ready=True, position="MID",
                 expected_minutes=80, npxg_per90=0.17, xa_per90=0.26, fpl_assist_per_xa=0.47,
                 assist_conversion_reliability=0.85, expected_goals=0.2, expected_assists=0.1,
                 team_projected_goals=2.0, team_nonpenalty_projected_goals=1.9,
                 team_penalty_projected_goals=0.1, team_assistability_rate=0.9,
                 penalty_taker_probability=0.0, venue="H"),
            dict(player_id=2, fixture_id=1, team_id=1, decision_ready=True, position="MID",
                 expected_minutes=79, npxg_per90=0.11, xa_per90=0.24, fpl_assist_per_xa=1.57,
                 assist_conversion_reliability=0.84, expected_goals=0.1, expected_assists=0.3,
                 team_projected_goals=2.0, team_nonpenalty_projected_goals=1.9,
                 team_penalty_projected_goals=0.1, team_assistability_rate=0.9,
                 penalty_taker_probability=0.0, venue="H"),
            dict(player_id=3, fixture_id=1, team_id=1, decision_ready=True, position="FWD",
                 expected_minutes=75, npxg_per90=0.45, xa_per90=0.08, fpl_assist_per_xa=1.0,
                 assist_conversion_reliability=0.7, expected_goals=0.5, expected_assists=0.05,
                 team_projected_goals=2.0, team_nonpenalty_projected_goals=1.9,
                 team_penalty_projected_goals=0.1, team_assistability_rate=0.9,
                 penalty_taker_probability=0.86, penalty_order=1, venue="H"),
        ]
        reallocate_team_attack(rows)
        self.assertGreater(rows[0]["assist_share"], rows[1]["assist_share"])
        self.assertGreater(rows[0]["expected_assists"], rows[1]["expected_assists"] * 0.9)
        self.assertAlmostEqual(sum(r["expected_goals"] for r in rows), 2.0, places=6)
        self.assertAlmostEqual(sum(r["assist_share"] for r in rows), 1.0, places=6)
        self.assertGreater(rows[2]["goal_share"], rows[0]["goal_share"])

    def test_ruled_out_attackers_reduce_team_lambda_and_raise_opponent_cs(self):
        roster = [
            dict(player_id=1, team_id=1, position="FWD", status="i",
                 chance_of_playing_next_round=0, starts=14, minutes=1200),
            dict(player_id=2, team_id=1, position="MID", status="i",
                 chance_of_playing_next_round=0, starts=13, minutes=1100),
            dict(player_id=3, team_id=1, position="MID", status="a",
                 chance_of_playing_next_round=100, starts=15, minutes=1300),
            dict(player_id=4, team_id=1, position="DEF", status="a",
                 chance_of_playing_next_round=100, starts=16, minutes=1440),
            dict(player_id=5, team_id=2, position="FWD", status="a",
                 chance_of_playing_next_round=100, starts=16, minutes=1400),
            dict(player_id=6, team_id=2, position="DEF", status="a",
                 chance_of_playing_next_round=100, starts=16, minutes=1440),
        ]
        healthy = team_availability_multipliers([
            dict(p, status="a", chance_of_playing_next_round=100) for p in roster if p["team_id"] == 1
        ], {
            1: dict(npxg_per90=0.56, xa_per90=0.08, expected_minutes=80, position="FWD"),
            2: dict(npxg_per90=0.22, xa_per90=0.18, expected_minutes=78, position="MID"),
            3: dict(npxg_per90=0.18, xa_per90=0.16, expected_minutes=80, position="MID"),
            4: dict(npxg_per90=0.06, xa_per90=0.05, expected_minutes=88, position="DEF"),
        })
        injured = team_availability_multipliers(
            [p for p in roster if p["team_id"] == 1],
            {
                1: dict(npxg_per90=0.56, xa_per90=0.08, expected_minutes=0, position="FWD"),
                2: dict(npxg_per90=0.22, xa_per90=0.18, expected_minutes=0, position="MID"),
                3: dict(npxg_per90=0.18, xa_per90=0.16, expected_minutes=80, position="MID"),
                4: dict(npxg_per90=0.06, xa_per90=0.05, expected_minutes=88, position="DEF"),
            })
        self.assertLess(injured["attack_multiplier"], healthy["attack_multiplier"])
        self.assertLess(injured["attack_multiplier"], 0.95)
        team = [dict(fixture_id=10, home_team_id=1, away_team_id=2,
                     model_lambda_home=1.40, model_lambda_away=1.20,
                     model_lambda_home_nonpenalty=1.30, model_lambda_home_penalty=0.10,
                     model_lambda_away_nonpenalty=1.12, model_lambda_away_penalty=0.08,
                     home_clean_sheet_probability=0.30, away_clean_sheet_probability=0.25)]
        players = [
            dict(player_id=1, fixture_id=10, team_id=1, npxg_per90=0.56, xa_per90=0.08,
                 expected_minutes=0, opponent_projected_goals=1.20, save_points=0.0,
                 penalty_save_points=0.0),
            dict(player_id=3, fixture_id=10, team_id=1, npxg_per90=0.18, xa_per90=0.16,
                 expected_minutes=80, opponent_projected_goals=1.20, save_points=0.0,
                 penalty_save_points=0.0),
            dict(player_id=5, fixture_id=10, team_id=2, npxg_per90=0.40, xa_per90=0.10,
                 expected_minutes=85, opponent_projected_goals=1.40, save_points=0.0,
                 penalty_save_points=0.0),
        ]
        apply_availability_to_team_lambdas(team, players, roster)
        self.assertLess(team[0]["model_lambda_home"], 1.40)
        self.assertGreater(team[0]["away_clean_sheet_probability"], 0.25)
        self.assertEqual(team[0]["availability_impact_status"], "applied")
        for side in ("home", "away"):
            self.assertAlmostEqual(
                team[0]["overall_fdr_" + side],
                (team[0]["attack_fdr_" + side] + team[0]["defence_fdr_" + side]) / 2.0)

    def test_distribution_includes_defensive_deductions_and_matches_xpts(self):
        row = dict(position="DEF", appearance_probability=1.0, start_probability=1.0,
                   sixty_minute_probability=0.95, expected_minutes=86.0,
                   expected_goals=0.12, expected_assists=0.08,
                   clean_sheet_earning_probability=0.28, defcon_probability=0.30,
                   bonus_1_probability=0.05, bonus_2_probability=0.04, bonus_3_probability=0.03,
                   opponent_projected_goals=1.35, save_points=0.0, penalty_save_points=0.0,
                   goals_conceded_deduction=-0.42, negative_event_deductions=-0.18,
                   minutes_bins={"0": 0.0, "1-59": 0.05, "60-89": 0.15, "90": 0.80},
                   decision_ready=True)
        summary = summarize_pmf(fixture_pmf(row))
        self.assertLess(summary["mean"], 4.6)
        self.assertGreater(summary["mean"], 1.5)

    def test_published_gw17_enrichment_reconciles_and_repairs_shares(self):
        doc = _load_published()
        doc["tables"]["player_fixture"] = [
            r for r in doc["tables"]["player_fixture"] if r.get("gameweek") == 17]
        doc["tables"]["player_gameweek"] = [
            r for r in doc["tables"]["player_gameweek"] if r.get("gameweek") == 17]
        doc["tables"]["team_fixture"] = [
            r for r in doc["tables"]["team_fixture"] if r.get("gameweek") == 17]
        enrich_edition(doc)
        rows = [r for r in doc["tables"]["player_fixture"]
                if r.get("gameweek") == 17 and r.get("decision_ready")]
        self.assertGreater(len(rows), 400)
        by_fixture = defaultdict(list)
        for row in rows:
            by_fixture[row["fixture_id"]].append(row)
            expected = (float(row["bonus_1_probability"]) + 2 * float(row["bonus_2_probability"])
                        + 3 * float(row["bonus_3_probability"]))
            self.assertAlmostEqual(row["bonus_points"], expected, places=6)
            self.assertLess(row["bonus_points"], 2.6)
            self.assertIsNotNone(row.get("points_mean"))
            self.assertLess(abs(row["analytical_xpts"] - row["points_mean"]), 0.85)
            if row.get("xpts_minutes_bin_total") is not None:
                self.assertLess(abs(row["analytical_xpts"] - row["xpts_minutes_bin_total"]), 0.85)
        for group in by_fixture.values():
            self.assertAlmostEqual(sum(r["bonus_points"] for r in group), 6.0, delta=0.15)
        for position in ("GK", "DEF", "MID", "FWD"):
            subset = [r for r in rows if r.get("position") == position]
            gap = mean(r["analytical_xpts"] - r["points_mean"] for r in subset)
            self.assertLess(abs(gap), 0.35, position)
        arsenal = [r for r in rows if r.get("team_name") == "Arsenal"]
        by_name = {r["player_name"]: r for r in arsenal}
        if "Ødegaard" in by_name and "Rice" in by_name:
            self.assertGreater(by_name["Ødegaard"]["xa_per90"], 0.15)
            self.assertGreater(by_name["Ødegaard"]["assist_share"],
                               by_name["Rice"]["assist_share"] * 0.75)
        self.assertTrue(any(
            (t.get("availability_home_attack_multiplier") or 1) < 0.99
            or (t.get("availability_away_attack_multiplier") or 1) < 0.99
            for t in doc["tables"]["team_fixture"] if t.get("gameweek") == 17))
        self.assertTrue(doc["metadata"]["match_bps"]["method"]
                        == "probability_weighted_expected_bonus")


if __name__ == "__main__":
    unittest.main()
