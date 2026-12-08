"""Exact notebook-body parity plus transparent, independently calculated controls."""
import ast
import hashlib
import inspect
import json
from pathlib import Path
from textwrap import dedent
from unittest import TestCase

from fpl_vortex_core.adapters import original_day2 as model


def example():
    p = dict(id=7, team=5, element_type=3, minutes=720, starts=8, ep_next="5.2",
             points_per_game="3.0", status="a", chance_of_playing_next_round=100)
    h = [dict(fixture=i, round=i, starts=1, minutes=90, kickoff_time=f"2026-09-{i:02}T14:00:00Z")
         for i in range(1, 9)]
    f = dict(team=5, gameweek=9, fdr=1, kickoff="2026-10-02T14:00:00Z")
    ctx = dict(history=h, rivals=[p], next_fixtures=[f], following_fixtures=[],
               target_gw=9, observed_at="2026-10-01T08:00:00Z", target_deadline="2026-10-02T11:00:00Z")
    return p, ctx


class Day2OriginalTests(TestCase):
    def test_archived_notebook_arithmetic_and_helpers_are_ast_identical(self):
        path = Path(__file__).resolve().parents[2] / "legacy_benchmarks/v1/notebooks/DAY2_source.ipynb"
        raw = path.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), "fe4ee65ca3ff71dc6adbd2aa04aaa0a76d6cf1ef2d6df65da37200ce88c29965")
        lines = "".join(json.loads(raw)["cells"][4]["source"]).splitlines()
        def archived(first, last):
            return ast.parse(dedent("\n".join(lines[first - 1:last]))).body
        def dump(nodes):
            return [ast.dump(n, include_attributes=False) for n in nodes]
        module = ast.parse(inspect.getsource(model))
        for node in archived(950, 997) + archived(1077, 1128) + archived(1160, 1164):
            self.assertIn(ast.dump(node), dump(module.body))
        func = ast.parse(inspect.getsource(model.day2_usage_projection)).body[0]
        self.assertIn(ast.dump(archived(1220, 1229)[0]), dump(func.body))
        loop = next(n for n in func.body if isinstance(n, ast.For) and isinstance(n.target, ast.Name) and n.target.id == "p")
        original = archived(1256, 1334)[0]
        self.assertEqual(dump(loop.body[:len(original.body)]), dump(original.body))

    def test_hand_calculated_availability_and_named_fallbacks(self):
        p, ctx = example()
        full = model.day2_usage_projection(p, **ctx)
        self.assertAlmostEqual(full["expected_minutes"], 90)
        self.assertEqual((full["xpts"], full["points_source"]), (5.2, "official_ep_next"))
        p.update(chance_of_playing_next_round=50, ep_next="0.0")
        r = model.day2_usage_projection(p, **ctx)
        start = (1 - .15 * .5) * .5
        sub = (1 - start) * .5 * .22
        expected = 90 * start + 16 * sub
        self.assertAlmostEqual(r["expected_minutes"], expected)
        self.assertAlmostEqual(r["xpts"], expected / 90 * 3)
        self.assertAlmostEqual(sum(r[k] for k in ("start_probability", "bench_probability", "no_appearance_probability")), 1)
        self.assertEqual(r["points_source"], "points_per_game_scaled")

    def test_day1_priority_and_partial_source_labels(self):
        p, ctx = example()
        override = dict(player_id=7, target_gameweek=9, target_deadline=ctx["target_deadline"],
                        observed_at=ctx["observed_at"], final_gameweek_xpts=6.0)
        r = model.day2_usage_projection(p, **ctx, day1=override)
        self.assertEqual((r["xpts"], r["expected_minutes"]), (6.0, 90))
        self.assertEqual((r["points_source"], r["minutes_source"]), ("DAY1_PHASE10_11", "DAY2_LIVE_USAGE_MODEL"))
        override.update(current_gw_expected_minutes=67, final_gameweek_xpts=None, current_gw_xpts=4.1)
        r = model.day2_usage_projection(p, **ctx, day1=override)
        self.assertEqual((r["xpts"], r["expected_minutes"]), (4.1, 67))
        override["target_gameweek"] = 10
        with self.assertRaisesRegex(ValueError, "does not match"):
            model.day2_usage_projection(p, **ctx, day1=override)

    def test_blank_double_and_leakage_not_silently_filled(self):
        p, ctx = example()
        self.assertIsNone(model.day2_usage_projection(p, **{**ctx, "next_fixtures": []}))
        with self.assertRaisesRegex(ValueError, "double"):
            model.day2_usage_projection(p, **{**ctx, "next_fixtures": ctx["next_fixtures"] * 2})
        ctx["history"][-1]["kickoff_time"] = ctx["target_deadline"]
        with self.assertRaisesRegex(ValueError, "history"):
            model.day2_usage_projection(p, **ctx)
