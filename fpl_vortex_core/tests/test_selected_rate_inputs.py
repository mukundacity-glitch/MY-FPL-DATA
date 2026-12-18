from pathlib import Path
import tempfile
import unittest
from fpl_vortex_core.publishing.selected_rate_inputs import compute


class SelectedRateInputs(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.season = self.root / "data/2026-2027"
        self.week = self.season / "By Gameweek/GW1"
        self.week.mkdir(parents=True)
        (self.season/"players.csv").write_text("player_id,player_code,position\n1,101,Forward\n")
        (self.week/"matches.csv").write_text("match_id,tournament,finished,kickoff_time,home_team,away_team,home_score,away_score,gameweek\na-prem-b,prem,True,2026-08-15T15:00:00,3,7,1,0,1\n")
        (self.week/"playermatchstats.csv").write_text("match_id,player_id,minutes_played,xg,xa,saves\na-prem-b,1,90,1.2,0.2,0\n")
        (self.week/"shots.csv").write_text("match_id,player_id,shot_index,situation,xg\na-prem-b,1,1,Penalty,0.7\n")
        self.opts = dict(players=[dict(player_id=1,player_code=101,position="FWD")],
                         fixtures=[dict(fixture_id=1,gameweek=1,home_code=3,away_code=7,
                                        kickoff_time="2026-08-15T15:00:00Z",home_score=1,away_score=0)],
                         season="2026-27",cutoff="2026-08-20T00:00:00Z",settled_gameweeks=[1])

    def test_exact_original_rate(self):
        result, receipt = compute(self.root, **self.opts)
        self.assertAlmostEqual(result[101]["npxg_per90"], .5)
        self.assertAlmostEqual(result[101]["penalty_xg_per90"], .7)
        self.assertEqual(receipt["fixtures"],1)

    def test_missing_penalty_ledger(self):
        (self.week/"shots.csv").write_text("match_id,player_id,shot_index,situation,xg\n")
        with self.assertRaisesRegex(ValueError,"Missing match or shot"):
            compute(self.root, **self.opts)

    def test_conflicting_fixture_and_player_identity(self):
        self.opts["fixtures"][0]["home_score"] = 2
        with self.assertRaisesRegex(ValueError,"does not reconcile"):
            compute(self.root, **self.opts)
        self.opts["players"][0]["player_code"] = 102
        with self.assertRaisesRegex(ValueError,"IDs disagree"):
            compute(self.root, **self.opts)
