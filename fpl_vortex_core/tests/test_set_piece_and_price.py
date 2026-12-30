import unittest

from fpl_vortex_core.player_math.price_change import apply_price_signals, player_price_signal
from fpl_vortex_core.player_math.set_piece_roles import (
    apply_roles_to_roster, reallocate_penalty_xg, structured_role)


class SetPieceAndPriceTests(unittest.TestCase):
    def test_structured_roles_from_bootstrap_orders(self):
        role = structured_role(dict(penalties_order=1, direct_freekicks_order=2,
                                    corners_and_indirect_freekicks_order=1))
        self.assertEqual(role["penalty_order"], 1)
        self.assertEqual(role["corner_fk_order"], 1)
        self.assertEqual(role["set_piece_role"], "PEN1|DFK2|COR1")
        self.assertTrue(role["penalties"])

    def test_override_reallocates_penalty_xg_without_inventing_team_total(self):
        roster = [
            dict(player_id=1, team_id=1, penalties_order=2, direct_freekicks_order=None,
                 corners_and_indirect_freekicks_order=None),
            dict(player_id=2, team_id=1, penalties_order=1, direct_freekicks_order=None,
                 corners_and_indirect_freekicks_order=None),
        ]
        apply_roles_to_roster(roster, dict(overrides=[
            dict(player_id=1, penalty_order=1),
            dict(player_id=2, penalty_order=2),
        ]))
        rows = [
            dict(player_id=1, team_id=1, appearance_probability=1.0, position="FWD",
                 expected_penalty_goals=0.02, expected_nonpenalty_goals=0.30,
                 expected_goals=0.32, goal_points=1.28, team_penalty_projected_goals=0.12),
            dict(player_id=2, team_id=1, appearance_probability=1.0, position="MID",
                 expected_penalty_goals=0.10, expected_nonpenalty_goals=0.20,
                 expected_goals=0.30, goal_points=1.50, team_penalty_projected_goals=0.12),
        ]
        reallocate_penalty_xg(rows, roster)
        self.assertEqual(rows[0]["penalty_order"], 1)
        self.assertGreater(rows[0]["expected_penalty_goals"], rows[1]["expected_penalty_goals"])
        self.assertAlmostEqual(rows[0]["expected_penalty_goals"] + rows[1]["expected_penalty_goals"],
                               0.12, places=9)

    def test_price_change_signal_from_official_transfers(self):
        signal = player_price_signal(dict(transfers_in_event=80000, transfers_out_event=10000,
                                          ownership_percent=20.0, price_change_percent=92.0))
        self.assertEqual(signal["net_transfers_event"], 70000)
        self.assertEqual(signal["price_change_band"], "rise_pressure")
        self.assertEqual(signal["price_change_signal"]["source"], "official_fpl_bootstrap")
        missing = player_price_signal(dict(ownership_percent=5.0))
        self.assertIsNone(missing["price_change_signal"])
        self.assertEqual(missing["price_change_status"], "unavailable")
        roster = [dict(player_id=1, transfers_in_event=10, transfers_out_event=40,
                       ownership_percent=8.0, price_change_percent=-85.0)]
        apply_price_signals(roster)
        self.assertEqual(roster[0]["price_change_band"], "fall_pressure")
