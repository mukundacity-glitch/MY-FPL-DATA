import unittest
from fpl_vortex_core.contracts.fpl_scoring import SEASON, score_manager_picks, transfer_hit_points


class ManagerScoringTests(unittest.TestCase):
    def test_paid_free_chip_and_negative_captain(self):
        xi, bench = range(1,12),range(12,16)
        rows = {p:dict(points=2,minutes=90) for p in range(1,16)}
        rows[1] = dict(points=-2,minutes=180)
        self.assertEqual(score_manager_picks(SEASON,xi,bench,captain=1,vice=2,outcomes=rows,
                        transfers_made=3,free_transfers=1),
                         dict(effective_captain=1,captain_bonus=-2,gross_points=16,hit_points=8,net_points=8))
        for chip in ("wildcard", "free_hit"):
            self.assertEqual(transfer_hit_points(SEASON, 15, 1, chip=chip), 0)
        self.assertEqual(transfer_hit_points(SEASON, 4, 5, chip="bench_boost"), 0)
        self.assertEqual(transfer_hit_points(SEASON, 4, 3, chip="triple_captain"), 4)

    def test_vice_fallback_bench_boost_and_double(self):
        xi, bench = range(1,12),range(12,16)
        rows = {p:dict(points=2,minutes=90) for p in range(1,16)}
        rows[12] = dict(points=0,minutes=0) # original captain was auto-subbed
        rows[2] = dict(points=9,minutes=145)
        common = dict(captain=12,vice=2,outcomes=rows,transfers_made=1,free_transfers=1)
        triple = score_manager_picks(SEASON,xi,bench,**common,chip="triple_captain")
        self.assertEqual((triple["effective_captain"],triple["captain_bonus"],triple["net_points"]),(2,18,47))
        boosted = score_manager_picks(SEASON,xi,bench,**common,chip="bench_boost")
        self.assertEqual((boosted["effective_captain"],boosted["net_points"]),(2,44))

    def test_wrong_season_unknown_chip_and_participating_captain_on_bench_fail(self):
        with self.assertRaises(ValueError):
            transfer_hit_points("2025-26", 1, 1)
        with self.assertRaises(ValueError):
            transfer_hit_points(SEASON, 1, 1, chip="unknown")
        with self.assertRaises(ValueError):
            score_manager_picks(SEASON,range(1,12),range(12,16),captain=12,vice=2,
                outcomes={p:dict(points=2,minutes=90) for p in range(1,16)},
                transfers_made=0,free_transfers=1)
