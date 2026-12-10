from unittest import TestCase
from fpl_vortex_core.adapters.day1_v22_verified_replay import allocate


class TestOriginalTeamAllocation(TestCase):
    def test_share_conservation_and_no_invented_penalty_taker(self):
        roster=[dict(player_id=1,expected_minutes=90,npxg_per90=.4,xa_per90=.2,penalty_taker_probability=0),
                dict(player_id=2,expected_minutes=45,npxg_per90=.4,xa_per90=.4,penalty_taker_probability=0)]
        r=allocate(roster,lambda_nonpenalty=1.5,lambda_penalty=.2,assists_per_goal=.6)
        self.assertAlmostEqual(r[1]["expected_nonpenalty_goals"],1.)
        self.assertAlmostEqual(r[2]["expected_nonpenalty_goals"],.5)
        self.assertAlmostEqual(r[1]["assist_points"],1.35)
        self.assertEqual(sum(x["expected_penalty_goals"] for x in r.values()),0)

    def test_no_nonpenalty_evidence_or_duplicate(self):
        row=dict(player_id=1,expected_minutes=0,npxg_per90=.4,xa_per90=.2,penalty_taker_probability=0)
        k=dict(lambda_nonpenalty=1.5,lambda_penalty=.2,assists_per_goal=.6)
        self.assertEqual(allocate([row],**k),{})
        with self.assertRaises(ValueError):
            allocate([row,row],**k)
