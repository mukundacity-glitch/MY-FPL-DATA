import hashlib
import importlib.util
import unittest
from collections import Counter
from itertools import combinations

from fpl_vortex_core.adapters.wcfh_research import run_fixture_squad
from test_fdr_archive_integration import ROOT, ARCHIVE, PIN


class ArchivedOptimizerTests(unittest.TestCase):
    @unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("numpy", "scipy")),
                         "install the FDR extra")
    def test_real_roster_and_independent_lineup_oracle(self):
        if not ARCHIVE.is_file() or hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() != PIN:
            self.skipTest("Pinned archive fixture unavailable")
        result = run_fixture_squad(ROOT, ARCHIVE, expected_sha256=PIN)
        self.assertEqual(result["gameweek"], 15)
        self.assertLessEqual(result["cost_tenths"], 1000)
        squad = result["selected"]
        self.assertEqual(len(squad), 15)
        self.assertEqual(Counter(p["position"] for p in squad), {"GK": 2, "DEF": 5, "MID": 5, "FWD": 3})
        self.assertLessEqual(max(Counter(p["club_id"] for p in squad).values()), 3)
        legal_scores = []
        for group in combinations(squad, 11):
            roles = Counter(p["position"] for p in group)
            if roles["GK"] == 1 and roles["DEF"] >= 3 and roles["MID"] >= 2 and roles["FWD"] >= 1:
                values = [p["weekly_points"][15] for p in group]
                legal_scores.append(sum(values) + max(values))
        self.assertAlmostEqual(result["lineup"]["captain_adjusted_xpts"], max(legal_scores))
