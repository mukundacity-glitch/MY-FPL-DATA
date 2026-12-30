from copy import deepcopy
from unittest import TestCase

from fpl_vortex_core.benchmark.transfer_replay import score_transfer_pair, selling_price, state_digest


def fixture_receipts(state, incumbent, challenger, settlement):
    return {name: dict(sha256=state_digest(payload), captured_at=payload[key])
            for name, payload, key in (
                ("state", state, "observed_at"), ("incumbent", incumbent, "submitted_at"),
                ("challenger", challenger, "submitted_at"), ("settlement", settlement, "observed_at"))}


def synthetic_score(*args):
    return score_transfer_pair(*args, receipts=fixture_receipts(*args))


def sample():
    positions = ["GK"] * 2 + ["DEF"] * 5 + ["MID"] * 5 + ["FWD"] * 3 + ["DEF", "MID"]
    market = [dict(id=i, position=pos, club=(i-1)%8+1, price_tenths=51 if i > 15 else 50)
              for i, pos in enumerate(positions, 1)]
    state = dict(gameweek=14, season="2026-27", deadline="2026-12-05T11:00:00Z",
                 observed_at="2026-12-05T07:00:00Z", free_transfers=1, bank_tenths=2,
                 squad=[[i, 50] for i in range(1, 16)], market=market)
    base = dict(state_sha256=state_digest(state), submitted_at="2026-12-05T09:00:00Z", chip=None,
                transfers=[], xi=[1,3,4,5,8,9,10,11,13,14,15], bench=[2,12,6,7], captain=13, vice=8)
    challenge = deepcopy(base)
    challenge["transfers"] = [{"out":3,"in":16},{"out":9,"in":17}]
    challenge["xi"] = [16 if i==3 else 17 if i==9 else i for i in base["xi"]]
    outcome = dict(gameweek=14, season="2026-27", observed_at="2026-12-07T19:00:00Z", data_checked=True,
                   players=[dict(id=i, minutes=90, played=True, points=5 if i <= 15 else 9)
                            for i in range(1, 18)])
    return state, base, challenge, outcome


class TransferReplayTests(TestCase):
    def test_compare_net_gain_and_cost_using_matched_origin(self):
        result = synthetic_score(*sample())
        self.assertEqual(result["incumbent"]["net_points"], 60)
        self.assertEqual(result["challenger"]["gross_points"], 68)
        self.assertEqual(result["challenger"]["hit_points"], 4)
        self.assertEqual(result["challenger"]["bank_tenths"], 0)
        self.assertEqual(result["challenger_gain_after_hits"], 4)
        self.assertFalse(result["promotion_allowed"])

    def test_prioritise_legal_bench_and_vice_captain(self):
        state, a, _, outcome = sample()
        for p in (1,3,13):
            outcome["players"][p-1].update(minutes=0, played=False, points=0)
        result = synthetic_score(state, a, a, outcome)["incumbent"]
        self.assertEqual(set(result["scoring_xi"]), set(a["xi"]) - {1,3,13} | {2,6,12})
        self.assertEqual(result["effective_captain"], 8)
        self.assertEqual(result["gross_points"], 60)

    def test_card_only_player_not_substituted_but_never_captains(self):
        state, a, _, outcome = sample()
        outcome["players"][12].update(minutes=0, played=True, points=-1)
        r = synthetic_score(state, a, a, outcome)["incumbent"]
        self.assertIn(13, r["scoring_xi"])
        self.assertEqual(r["effective_captain"], 8)
        self.assertEqual(r["net_points"], 54)

    def test_net_price_gain_and_decline(self):
        self.assertEqual(selling_price(75, 78), 76)
        self.assertEqual(selling_price(50, 47), 47)

    def test_unsafe_decision_rejected(self):
        for name, change, message in [
            ("submitted_at", "2026-12-05T11:00:00Z", "required window"),
            ("state_sha256", "a"*64, "pre-deadline"),
            ("chip", "free_hit", "chips"),
            ("transfers", [{"out": 3, "in": 17}], "changes position"),
            ("xi", [1]*11, "Repeated"),
        ]:
            with self.subTest(name=name):
                state, base, challenge, outcome = sample()
                challenge[name] = change
                with self.assertRaisesRegex(ValueError, message):
                    synthetic_score(state, base, challenge, outcome)

    def test_missing_result_is_not_zero(self):
        state, base, challenge, outcome = sample()
        outcome["players"].pop()
        with self.assertRaisesRegex(ValueError, "Missing official"):
            synthetic_score(state, base, challenge, outcome)

    def test_synthetic_state_scores_against_actual_pinned_fpl_results(self):
        from hashlib import sha256
        import gzip
        import json
        from test_fdr_archive_integration import ARCHIVE, PIN

        if sha256(ARCHIVE.read_bytes()).hexdigest() != PIN:
            self.skipTest("Pinned official outcome archive unavailable")
        with gzip.open(ARCHIVE) as stream:
            archive = json.load(stream)
        state, a, b, _ = sample()
        # Keep this explicitly synthetic: only the points and participation are
        # real. No actual manager state or pre-deadline policy decision is claimed.
        final = archive["live"]["14"]["elements"]
        reference = {p["id"]: p for p in final}
        candidates = [p for p in final if p["stats"]["minutes"] > 0][:17]
        relabel = {i: p["id"] for i, p in enumerate(candidates, 1)}
        for row in state["market"]:
            row["id"] = relabel[row["id"]]
        state["squad"] = [[relabel[player], price] for player, price in state["squad"]]
        settlement = {"season": "2026-27", "gameweek": 14, "data_checked": archive["bootstrap"]["events"][13]["data_checked"],
                      "observed_at": archive["source_snapshot_at"],
                      "players": [dict(id=p["id"], minutes=p["stats"]["minutes"], played=True,
                                       points=p["stats"]["total_points"]) for p in candidates]}
        expect = []
        for plan in (a, b):
            plan["state_sha256"] = state_digest(state)
            for key in ("xi", "bench"):
                plan[key] = [relabel[p] for p in plan[key]]
            for key in ("captain", "vice"):
                plan[key] = relabel[plan[key]]
            for tr in plan["transfers"]:
                tr["out"], tr["in"] = relabel[tr["out"]], relabel[tr["in"]]
            expect.append(sum(reference[p]["stats"]["total_points"] for p in plan["xi"] + [plan["captain"]]))
        result = synthetic_score(state, a, b, settlement)
        self.assertEqual(result["incumbent"]["net_points"], expect[0])
        self.assertEqual(result["challenger"]["net_points"], expect[1] - 4)

    def test_post_result_captain_edit_fails_even_with_unchanged_state(self):
        state, base, challenge, outcome = sample()
        fixed = fixture_receipts(state, base, challenge, outcome)
        challenge["captain"] = 14
        with self.assertRaisesRegex(ValueError, "pinned challenger digest"):
            score_transfer_pair(state, base, challenge, outcome, receipts=fixed)

    def test_state_capture_after_plan_submission_is_rejected(self):
        state,base,challenge,outcome=sample()
        pins=fixture_receipts(state,base,challenge,outcome)
        pins["state"]["captured_at"]="2026-12-05T10:00:00Z"
        with self.assertRaisesRegex(ValueError,"before its state"):
            score_transfer_pair(state,base,challenge,outcome,receipts=pins)

    def test_equal_deadline_is_not_settlement(self):
        state, base, challenge, outcome = sample()
        outcome["observed_at"] = state["deadline"]
        with self.assertRaisesRegex(ValueError, "official settlement required"):
            synthetic_score(state, base, challenge, outcome)
