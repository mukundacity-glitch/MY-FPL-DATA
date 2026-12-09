"""Differential oracle: execute ONLY named definitions from the SHA-pinned archive."""
import ast
import math
import hashlib
import json
import random
import unittest
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from fpl_vortex_core.adapters import original_day3 as adapter

ROOT = Path(__file__).resolve().parents[2]


class Day3Kernels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = (ROOT / "legacy_benchmarks/v1/notebooks/DAY3_source.ipynb").read_bytes()
        assert hashlib.sha256(data).hexdigest() == adapter.SOURCE_SHA256
        cells = json.loads(data)["cells"]
        cls.oracle = ns = dict(math=math, np=np, pd=pd, combinations=combinations,
                              _PHASE10_DRAFT_FAST=True, _PHASE10_DRAFT_MINUTE_SUPPORT={},
                              PHASE10_FULL_APPEARANCE_MINUTES=60,
                              PHASE10_FPL_RULES={"bonus_points_by_rank": {1: 3, 2: 2, 3: 1}})
        wanted = {"_vx_phase10_minutes_distribution", "_vx_phase10_competition_bonus_awards", "_vx_phase11_best_lineup"}
        wanted.update({"_vx_phase4_poisson_pmf", "_vx_phase4_poisson_vector", "_vx_phase4_adaptive_poisson_vector",
                       "vx_phase6_tau", "_vx_phase6_adaptive_joint", "_vx_phase6_fixture_probabilities"})
        for i in (11, 14, 18, 19):
            nodes = ast.parse("".join(cells[i]["source"])).body
            module = ast.Module(body=[n for n in nodes if isinstance(n, ast.FunctionDef) and n.name in wanted], type_ignores=[])
            exec(compile(module, "pinned-day3-oracle", "exec"), ns)
        assert wanted <= ns.keys()

    def test_pmf(self):
        r = random.Random(2603)
        cases = [(0., 0., 0.), (1., 1., 90.), (1., 0., 90.), (.5, .3, 88.)]
        for _ in range(200):
            app = r.random()
            cases.append((app, app*r.random(), r.uniform(0, 90)))
        for app, p60, mean in cases:
            expected = self.oracle['_vx_phase10_minutes_distribution'](1, app, p60, mean)
            actual = adapter.minutes_distribution(app, p60, mean)
            self.assertEqual(actual, expected)
            self.assertAlmostEqual(sum(p for _, p in actual), 1.)

    def test_competition_rank(self):
        r = random.Random(873)
        for _ in range(100):
            scores = [r.randrange(-2, 7) for _ in range(30)]
            played = [bool(r.randrange(2)) for _ in scores]
            actual = adapter.bonus_awards(scores, played)
            self.assertEqual(actual, self.oracle['_vx_phase10_competition_bonus_awards'](scores, played).tolist())
        self.assertEqual(adapter.bonus_awards([50, 50, 48, 99], [True, True, True, False]), [3,3,1,0])

    def test_lineup_original_scores_and_ties(self):
        # This is a counterfactual squad, NOT an archived manager choice.
        rows = json.loads((ROOT / "data/seed/player_gameweek_forecast.json").read_text())
        candidates = [r for r in rows if r["gameweek"] == 13 and r["gameweek_expected_points"] is not None]
        squad, clubs = [], {}
        for pos, count in [('GK', 2), ('DEF', 5), ('MID', 5), ('FWD', 3)]:
            used = 0
            for row in sorted(candidates, key=lambda x:-x['gameweek_expected_points']):
                if used == count: break
                if row['position'] != pos or clubs.get(row['team_id'],0) >= 3: continue
                clubs[row['team_id']] = clubs.get(row['team_id'],0)+1
                squad.append(row); used += 1
        for case in (squad, [dict(r, gameweek_expected_points=0.) for r in squad]):
            inputs = pd.DataFrame(case); key = "gameweek_expected_points"
            xi, bench = self.oracle['_vx_phase11_best_lineup'](inputs, key)
            self.assertEqual(adapter.best_lineup(case, key), (xi.player_id.tolist(), bench.player_id.tolist()))

    def test_invalid_inputs(self):
        for args in [(float('nan'), 0, 0), (.1,.2,20), (0,0,91), (True,0,0)]:
            with self.assertRaises(ValueError): adapter.minutes_distribution(*args)
        with self.assertRaises(ValueError): adapter.best_lineup([])
        with self.assertRaises(ValueError): adapter.bonus_awards([float('nan')],[True])

    def test_archived_fixture_probabilities(self):
        rows = json.loads((ROOT/"data/seed/team_fdr.json").read_text())
        self.assertGreaterEqual(len(rows), 10)
        for row in rows:
            h, a = row["model_lambda_home"], row["model_lambda_away"]
            for rho in (0., -.05, .05):
                actual = adapter.fixture_probabilities(h, a, rho)
                oracle = self.oracle["_vx_phase6_fixture_probabilities"](h, a, rho)
                for key, value in oracle.items():
                    self.assertAlmostEqual(actual[key], value, places=11)
                self.assertAlmostEqual(actual["home_clean_sheet_probability"], row["home_clean_sheet_probability"], places=11)
        with self.assertRaises(ValueError): adapter.fixture_probabilities(2., 2., 1.)
