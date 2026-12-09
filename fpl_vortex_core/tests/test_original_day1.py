"""Side-effect-free, executable parity against the SHA-pinned Phase 10 notebook."""
import ast
import hashlib
import math
from pathlib import Path
from textwrap import dedent
from unittest import TestCase

import numpy as np
import pandas as pd

from fpl_vortex_core.adapters import original_day1 as model


def case(pos="MID"):
    row = dict(player_id=2, player_code=422, fixture_id=65, position=pos, calculation_status="READY",
               expected_nonpenalty_goals=.34, expected_penalty_goals=.08, assist_points=.7,
               opponent_projected_goals=1.35, appearance_probability=.85, sixty_minute_probability=.7,
               expected_minutes=65.)
    features = dict(player_id=2, player_code=422, defcon_probability=.12, bonus_probability=.28,
                    bonus_points_per_appearance=.52, yellow_cards_per_appearance=.15,
                    red_cards_per_appearance=.008, own_goals_per_appearance=.001,
                    penalty_misses_per_appearance=.004, saves_per90=3.4, penalty_saves_per_appearance=.02)
    return row, features


class Day1FixtureTests(TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[2] / "legacy_benchmarks/v1/youtube/1_final_day1.py"
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != "8b9b0654308562da96b14afb9df6df957cacf2391277b463352c338705b3847e":
            raise AssertionError("Pinned original changed")
        s = raw.decode()
        names = {f"_vx_phase10_{k}" for k in ["weighted_mean", "minutes_distribution", "expected_floor_poisson",
                 "prob_ge_poisson", "return_stats", "simulate_fixture_return"]}
        constants = [n for n in ast.parse(s).body if isinstance(n, ast.Assign) and len(n.targets)==1
                     and isinstance(n.targets[0], ast.Name) and n.targets[0].id.startswith("PHASE10_")
                     and hasattr(model, n.targets[0].id)]
        functions = [n for n in ast.parse(s).body if isinstance(n, ast.FunctionDef) and n.name in names]
        cls.original = {"np":np, "pd":pd, "math":math}
        exec(compile(ast.Module(constants + functions, type_ignores=[]), str(path), "exec"), cls.original)
        block = s[s.index("            appearance_points = float(app + p60)"):s.index("            team_conf =", s.index("            appearance_points = float(app + p60)"))]
        cls.analytic = compile(dedent(block), str(path), "exec")

    def test_original_analytic_and_seeded_mc_four_positions(self):
        for pos in ("GK","DEF","MID","FWD"):
            for hist in ([], [(12, 1), (39, 4), (65, 2), (90, 1)]):
                row, f = case(pos)
                ns = dict(self.original)
                # Functions share their defining globals so populate shared original role tables.
                self.original["_role"] = pd.DataFrame([dict(minutes_played=m, recency_weight=w, player_code=422) for m,w in hist])
                self.original["_phase10_feature_idx"] = pd.DataFrame([f]).set_index("player_id")
                ns.update(p=f, pos=pos, app=.85, p60=.7, mins=65, mu_goal=.34+.08, mu_assist=.7/3,
                          lam_against=1.35, allocation_ready=True)
                exec(self.analytic, ns)
                expected = ns["_vx_phase10_return_stats"](ns["_vx_phase10_simulate_fixture_return"](row))
                actual = model.fixture_projection(row, f, hist, season="2026-27")
                self.assertEqual(actual["fixture_expected_points"], ns["xpts"])
                self.assertEqual(actual["minutes_pmf"], ns["minutes_pmf"])
                self.assertEqual(expected, {k:actual[k] for k in expected})

    def test_closed_form_no_returns_and_clean_sheet(self):
        row, features = case("DEF")
        row.update(appearance_probability=1, sixty_minute_probability=1, expected_minutes=90,
                   expected_nonpenalty_goals=0, expected_penalty_goals=0, assist_points=0,
                   opponent_projected_goals=0)
        features.update({k:0 for k in features if k not in ("player_id","player_code")})
        result = model.fixture_projection(row, features, [], season="2026-27")
        self.assertEqual(result["fixture_expected_points"],6)
        self.assertEqual(result["return_mc_mean"],6)
        self.assertEqual(result["return_mc_std"],0)
        self.assertEqual(result["prob_10_plus"],0)

    def test_refuses_invalid_or_unavailable_inputs(self):
        row, f = case()
        for change in (dict(calculation_status="blocked"),dict(expected_minutes=86),
                       dict(expected_nonpenalty_goals=float("nan")),dict(assist_points=None)):
            with self.assertRaises(ValueError):
                model.fixture_projection(dict(row,**change),f,[],season="2026-27")
        with self.assertRaises(ValueError):
            model.fixture_projection(row,dict(f,player_id=99),[],season="2026-27")
        with self.assertRaises(ValueError):
            model.fixture_projection(row,f,[],season="2024-25")
