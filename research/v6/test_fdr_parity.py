"""Pinned standalone score-kernel and hub planning parity (not accuracy testing)."""
import json
import math
from pathlib import Path
import unittest
from vortex_math import metrics


class FdrParity(unittest.TestCase):
    def test_matched_fixture_reference(self):
        ref = json.loads(Path(__file__).with_name("fdr_parity_reference.json").read_text())
        identities = set()
        for row in ref["rows"]:
            r = dict(zip(ref["fields"], row, strict=True))
            fixture = r["fixture_id"]
            self.assertNotIn(fixture, identities)
            identities.add(fixture)
            self.assertNotEqual(r["home_team_id"], r["away_team_id"])
            f = metrics.fdr_fixture(r["home_rate"], r["away_rate"])
            for side in ("home", "away"):
                self.assertAlmostEqual(f["model_lambda_" + side], r[side + "_rate"], places=14)
                self.assertLessEqual(abs(f["model_lambda_" + side] - r["standalone_" + side + "_xg"]), 2e-8)
                cs = f[side + "_clean_sheet_probability"]
                self.assertLessEqual(abs(cs - r["standalone_" + side + "_cs"]), 1e-9)
                self.assertAlmostEqual(cs, r["hub_" + side + "_cs"], places=12)
                self.assertAlmostEqual(f["overall_fdr_" + side], r["hub_" + side + "_fdr"], places=12)
                self.assertAlmostEqual(f["overall_fdr_" + side],
                    (f["attack_fdr_" + side] + f["defence_fdr_" + side]) / 2, places=14)
                self.assertIn(f["attack_fdr_" + side + "_colour_band"], ("Green", "Blue", "Grey", "Red"))
                self.assertTrue(1 <= f["overall_fdr_" + side] <= 5)
            for key in ("home_win", "away_win", "draw"):
                self.assertLessEqual(abs(f[key + "_probability"] - r["standalone_" + key]), 1e-9)
            self.assertAlmostEqual(sum(f[key + "_probability"] for key in ("home_win", "away_win", "draw")), 1, places=12)
        self.assertEqual(len(identities), 220)

    def test_validation_symmetry_and_immutability(self):
        for bad in (0, -1, True, float("nan"), float("inf"), 41, None):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                metrics.fdr_fixture(bad, 1.5)
        a = metrics.fdr_fixture(0.4, 3.2)
        b = metrics.fdr_fixture(3.2, 0.4)
        self.assertEqual(a["overall_fdr_home"], b["overall_fdr_away"])
        self.assertEqual(a["home_clean_sheet_probability"], b["away_clean_sheet_probability"])
        self.assertLess(b["attack_fdr_home"], a["attack_fdr_home"])
        self.assertLess(b["defence_fdr_home"], a["defence_fdr_home"])
        with self.assertRaises(TypeError):
            a["overall_fdr_home"] = 0


if __name__ == "__main__":
    unittest.main()
