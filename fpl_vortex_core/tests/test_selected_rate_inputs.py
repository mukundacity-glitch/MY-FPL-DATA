from pathlib import Path
import tempfile
import unittest
from fpl_vortex_core.publishing.selected_rate_inputs import compute, reconcile_penalty_ids
from fpl_vortex_core.ingestion.provider_history import ProviderLedgerPending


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
        (self.week/"playermatchstats.csv").write_text("match_id,player_id,minutes_played,xg,xa,saves,penalties_scored,penalties_missed\na-prem-b,1,90,1.2,0.2,0,1,0\n")
        (self.week/"shots.csv").write_text("match_id,player_id,shot_index,situation,xg,outcome\na-prem-b,1,1,Penalty,0.7,goal\n")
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
        (self.week/"shots.csv").write_text("match_id,player_id,shot_index,situation,xg,outcome\n")
        with self.assertRaises(ProviderLedgerPending) as caught:
            compute(self.root, **self.opts)
        self.assertEqual(caught.exception.gameweek, 1)
        self.assertEqual(caught.exception.match_id, "a-prem-b")
        self.assertEqual(caught.exception.missing, ("shots",))

    def test_conflicting_fixture_and_player_identity(self):
        self.opts["fixtures"][0]["home_score"] = 2
        with self.assertRaisesRegex(ValueError,"does not reconcile"):
            compute(self.root, **self.opts)
        self.opts["players"][0]["player_code"] = 102
        with self.assertRaisesRegex(ValueError,"IDs disagree"):
            compute(self.root, **self.opts)

    def test_blank_penalty_id_recovers_original_rate(self):
        (self.week/"shots.csv").write_text(
            "match_id,player_id,shot_index,situation,xg,outcome\n"
            "a-prem-b,,1,Penalty,0.7,goal\n")
        result, receipt = compute(self.root, **self.opts)
        self.assertAlmostEqual(result[101]["npxg_per90"], .5)
        self.assertAlmostEqual(result[101]["penalty_xg_per90"], .7)
        self.assertEqual(receipt["recovered_penalty_ids"][0]["player_id"], 1)

    def test_remaining_count_after_identified_penalty(self):
        shots = [dict(match_id="m-prem-x", player_id="1", shot_index="1", situation="penalty", outcome="goal"),
                 dict(match_id="m-prem-x", player_id="", shot_index="2", situation="penalty", outcome="goal")]
        stats = [dict(match_id="m-prem-x", player_id=str(pid), penalties_scored="1", penalties_missed="0")
                 for pid in (1, 2)]
        self.assertEqual(reconcile_penalty_ids(shots, stats, {1: 101, 2: 102})[0]["player_id"], 2)
        self.assertEqual(shots[1]["player_id"], "2")

    def test_ambiguous_missing_ids_are_not_guessed(self):
        shots = [dict(match_id="m-prem-x", player_id="", shot_index=str(idx), situation="penalty", outcome="post")
                 for idx in (1, 2)]
        stats = [dict(match_id="m-prem-x", player_id=str(pid), penalties_scored="0", penalties_missed="1")
                 for pid in (1, 2)]
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            reconcile_penalty_ids(shots, stats, {1: 101, 2: 102})

    def test_provider_save_alias_matches_saved_rates_and_receipt(self):
        (self.week/"playermatchstats.csv").write_text(
            "match_id,player_id,minutes_played,xg,xa,saves,penalties_scored,penalties_missed\n"
            "a-prem-b,1,90,1.2,0.2,0,0,1\n")
        def run(outcome):
            (self.week/"shots.csv").write_text(
                "match_id,player_id,shot_index,situation,xg,outcome\n"
                f"a-prem-b,,1,Penalty,0.7,{outcome}\n")
            rates, receipt = compute(self.root, **self.opts)
            return rates, receipt["recovered_penalty_ids"]

        expected, recovered = run("saved")
        self.assertAlmostEqual(expected[101]["npxg_per90"], .5)
        self.assertAlmostEqual(expected[101]["penalty_xg_per90"], .7)
        self.assertEqual(recovered[0]["player_id"], 1)
        for alias in ("save", "SAVE"):
            with self.subTest(alias=alias):
                self.assertEqual(run(alias), (expected, recovered))

    def test_save_consumes_identified_misses_before_blank_recovery(self):
        shots = [dict(match_id="m-prem-x", player_id="1", shot_index="1", situation="penalty", outcome="save"),
                 dict(match_id="m-prem-x", player_id="", shot_index="2", situation="penalty", outcome="saved")]
        stats = [dict(match_id="m-prem-x", player_id=str(pid), penalties_scored="0", penalties_missed="1")
                 for pid in (1, 2)]
        self.assertEqual(reconcile_penalty_ids(shots, stats, {1: 101, 2: 102})[0]["player_id"], 2)
        self.assertEqual(shots[1]["player_id"], "2")

    def test_save_requires_a_unique_matching_missed_penalty_count(self):
        for counts in ((0, 0), (1, 1)):
            with self.subTest(counts=counts):
                shots = [dict(match_id="m-prem-x", player_id="", shot_index="1", situation="penalty", outcome="save")]
                stats = [dict(match_id="m-prem-x", player_id=str(pid), penalties_scored="0", penalties_missed=str(count))
                         for pid, count in enumerate(counts, 1)]
                with self.assertRaisesRegex(ValueError, "Ambiguous or inconsistent"):
                    reconcile_penalty_ids(shots, stats, {1: 101, 2: 102})
                self.assertEqual(shots[0]["player_id"], "")

    def test_unknown_penalty_outcome_still_fails_closed(self):
        shots = [dict(match_id="m-prem-x", player_id="", shot_index="1", situation="penalty", outcome="unknown")]
        stats = [dict(match_id="m-prem-x", player_id="1", penalties_scored="0", penalties_missed="1")]
        with self.assertRaisesRegex(ValueError, "Unrecognized penalty outcome"):
            reconcile_penalty_ids(shots, stats, {1: 101})
        self.assertEqual(shots[0]["player_id"], "")
