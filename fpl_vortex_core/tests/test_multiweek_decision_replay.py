from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import gzip
import json
from unittest import TestCase

from fpl_vortex_core.benchmark.multiweek_decision_replay import replay
from fpl_vortex_core.benchmark.transfer_replay import state_digest
from test_transfer_replay import sample


def _pin(r):
    def add(name,payload,key):
        r["receipts"][name]={"sha256":state_digest(payload),"captured_at":payload[key]}
    r["receipts"]={}
    add("market",r["market"],"observed_at")
    add("settlement",r["settlement"],"observed_at")
    for strategy in ("incumbent","challenger"):
        item=r[strategy]
        item["plan"]["state_sha256"]=state_digest(item["state"])
        add(strategy+"_state",item["state"],"observed_at")
        add(strategy+"_plan",item["plan"],"submitted_at")
    return r


def scenario(chip="free_hit"):
    orig,a,b,settled=sample()
    orig["used_chips"]=[]
    rounds=[]
    for n in range(2):
        state=deepcopy(orig)
        gameweek=13+n
        dt="2026-11-28" if n==0 else "2026-12-05"
        state.update(gameweek=gameweek,observed_at=dt+"T07:00:00Z",deadline=dt+"T11:00:00Z")
        record=dict(market={"season":state["season"],"gameweek":gameweek,"deadline":state["deadline"],
                             "observed_at":state["observed_at"],"players":deepcopy(state["market"])},
                    settlement={**deepcopy(settled),"gameweek":gameweek,"finished":True})
        for path,template in (("incumbent",a),("challenger",b if n==0 else a)):
            own,plan=deepcopy(state),deepcopy(template)
            plan["submitted_at"]=dt+"T09:00:00Z"
            if n==0 and path=="challenger":
                plan["chip"]=chip
            if n==1:
                own["free_transfers"]=2 if path=="incumbent" else 1
                if chip is not None and path=="challenger":
                    own["used_chips"]=[dict(chip=chip,gameweek=13)]
                if path=="challenger" and chip!="free_hit":
                    own["bank_tenths"]=0
                    replacements={3:16,9:17}
                    own["squad"]=[[replacements.get(p,p),51 if p in replacements else price] for p,price in own["squad"]]
                    plan["xi"]=[replacements.get(p,p) for p in plan["xi"]]
            record[path]=dict(state=own,plan=plan)
        rounds.append(_pin(record))
    return rounds


class MultiweekReplayTests(TestCase):
    def test_wildcard_and_free_hit_differ_on_same_two_rounds(self):
        fh=replay(scenario())
        wc=replay(scenario("wildcard"))
        self.assertEqual(fh["net_points"],{"incumbent":120,"challenger":128})
        self.assertEqual(wc["net_points"],{"incumbent":120,"challenger":136})
        self.assertEqual(fh["rounds"]["challenger"][0]["next_bank_tenths"],2)
        self.assertEqual(wc["rounds"]["challenger"][0]["next_bank_tenths"],0)
        self.assertEqual(fh["rounds"]["challenger"][0]["next_free_transfers"],1)
        self.assertFalse(fh["promotion_allowed"])

    def test_hits_follow_the_same_branch_and_cannot_flip_later(self):
        rows=scenario(None)
        result=replay(rows)
        self.assertEqual(result["rounds"]["challenger"][0]["hit_points"],4)
        self.assertEqual(result["net_points"]["challenger"],132)
        rows[1]["challenger"]["state"]["bank_tenths"]=2
        with self.assertRaisesRegex(ValueError,"state transition"):
            replay([rows[0],_pin(rows[1])])

    def test_real_life_club_change_grandfathers_carry_over_not_new_buys(self):
        choices=scenario()
        for i,record in enumerate(choices):
            market=record["market"]["players"]
            next(p for p in market if p["id"]==10)["club"]=1
            if i:
                next(p for p in market if p["id"]==11)["club"]=1
            for side in ("incumbent","challenger"):
                record[side]["state"]["market"]=deepcopy(market)
            _pin(record)
        self.assertEqual(replay(choices)["net_points"]["incumbent"],120)
        plan=choices[1]["incumbent"]["plan"]
        plan["transfers"]=[{"out":3,"in":16}]
        plan["xi"]=[16 if p==3 else p for p in plan["xi"]]
        with self.assertRaisesRegex(ValueError,"Illegal 15-player squad"):
            replay([choices[0],_pin(choices[1])])

    def test_provisional_round_does_not_score(self):
        choices=scenario()
        choices[1]["settlement"]["finished"]=False
        with self.assertRaisesRegex(ValueError,"official settled rounds"):
            replay([choices[0],_pin(choices[1])])

    def test_pin_and_predecision_time_and_initial_state(self):
        choices=scenario()
        choices[0]["receipts"]["challenger_state"]["captured_at"]="2026-11-28T10:00:00Z"
        with self.assertRaisesRegex(ValueError,"before its state"):
            replay(choices)
        choices=scenario()
        choices[0]["challenger"]["state"]["bank_tenths"]=3
        with self.assertRaisesRegex(ValueError,"same initial"):
            replay([_pin(choices[0]),choices[1]])
        choices=scenario()
        choices[0]["challenger"]["plan"]["captain"]=11
        with self.assertRaisesRegex(ValueError,"independently pinned"):
            replay(choices)

    def test_second_free_hit_half_reset_still_needs_gap(self):
        choices=scenario()
        for i,record in enumerate(choices):
            gw=19+i
            record["market"]["gameweek"]=record["settlement"]["gameweek"]=gw
            for path in ("incumbent","challenger"):
                record[path]["state"]["gameweek"]=gw
            if i:
                record["challenger"]["state"]["used_chips"][0]["gameweek"]=19
                record["challenger"]["plan"]["chip"]="free_hit"
            _pin(record)
        with self.assertRaisesRegex(ValueError,"consecutive"):
            replay(choices)

    def test_counterfactual_chips_with_two_genuine_settled_outcomes(self):
        raw=(Path(__file__).resolve().parents[2]/"fpl_vortex_core/tests/fixtures/independent_archive_4a18831.json.gz").read_bytes()
        self.assertEqual(sha256(raw).hexdigest(),"4a18831a1d109ef92b549223c6ef0f06776fa1d0d45b56460041104096d4b707")
        original=json.loads(gzip.decompress(raw))
        # Only outcomes are real. Prices, manager plans and source timestamps
        # are test controls; they were not captured from historical managers.
        by_gw={g:{p["id"]:p["stats"] for p in original["live"][str(g)]["elements"]}
               for g in (13,14)}
        ids=[p for p in sorted(by_gw[13].keys() & by_gw[14].keys()) if
             all(by_gw[g][p]["minutes"]>0 for g in (13,14))][:17]
        lookup=dict(enumerate(ids,1))
        cases=scenario()
        expect={}
        for n,r in enumerate(cases):
            gw=13+n
            r["settlement"].update(data_checked=original["bootstrap"]["events"][gw-1]["data_checked"],
                finished=original["bootstrap"]["events"][gw-1]["finished"],
                observed_at=original["source_snapshot_at"],players=[
                    dict(id=p,points=by_gw[gw][p]["total_points"],minutes=by_gw[gw][p]["minutes"],played=True) for p in ids])
            for side in ("incumbent","challenger"):
                state,plan=r[side]["state"],r[side]["plan"]
                r["market"]["players"]=[{**u,"id":lookup[u["id"]]} for u in state["market"]]
                state["squad"]=[[lookup[p],price] for p,price in state["squad"]]
                for k in ("xi","bench"):
                    plan[k]=[lookup[p] for p in plan[k]]
                for k in ("captain","vice"):
                    plan[k]=lookup[plan[k]]
                plan["transfers"]=[{k:lookup[p] for k,p in tr.items()} for tr in plan["transfers"]]
                expect[side]=expect.get(side,0)+sum(by_gw[gw][p]["total_points"] for p in plan["xi"]+[plan["captain"]])
            for side in ("incumbent","challenger"):
                r[side]["state"]["market"]=r["market"]["players"]
            _pin(r)
        self.assertEqual(replay(cases)["net_points"],expect)
