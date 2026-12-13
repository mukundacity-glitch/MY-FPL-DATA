from datetime import datetime, timezone
from hashlib import sha256
from itertools import combinations
import json
import unittest

from fpl_vortex_core.publishing.personal_decisions import lineup, recommend

NOW = datetime(2026,12,10,5,tzinfo=timezone.utc)


def sample():
    meta = dict(season="2026-27", start_gameweek=15, calculated_at="2026-12-10T04:00:00Z",
                target_deadline="2026-12-12T13:30:00Z")
    roster = [dict(player_id=i, team_id=(i-1)//3+1, position=p, price=5.0, status="a")
              for i,p in enumerate(["GK"]*2+["DEF"]*5+["MID"]*5+["FWD"]*3+["DEF"],1)]
    weekly = [dict(player_id=p["player_id"], team_id=p["team_id"], season=meta["season"],
                   gameweek=gw, coverage="complete",
                   gameweek_expected_points=10 if p["player_id"]==16 else 3)
              for p in roster for gw in range(15,20)]
    doc = dict(metadata=meta,roster=roster,tables=dict(player_gameweek=weekly))
    receipt = dict(meta,engine_commit="a"*40,run_id="123")
    state = dict(schema_version=1, season="2026-27", gameweek=15, captured_at="2026-12-10T04:30:00Z",
                 source="manager_confirmed", active_chip=None, bank_tenths=0, free_transfers=0,
                 squad=[dict(player_id=i,selling_price_tenths=50) for i in range(1,16)])
    return doc,receipt,state


def solve(doc, receipt, state):
    raw = json.dumps(doc).encode()
    digest = sha256(raw).hexdigest()
    return recommend(raw,dict(receipt,forecast_sha256=digest),state,expected_sha256=digest,now=NOW)


class DecisionsTest(unittest.TestCase):
    def test_supplied_selling_price_and_hit(self):
        doc,r,s = sample()
        choice = solve(doc,r,s)
        self.assertEqual(choice["transfer_options"][0]["in_player_id"],16)
        self.assertEqual(choice["transfer_options"][0]["hit_points"],4)
        self.assertAlmostEqual(choice["transfer_options"][0]["net_expected_gain"],66)
        s.update(free_transfers=1)
        self.assertEqual(solve(doc,r,s)["transfer_options"][0]["hit_points"],0)
        for p in s["squad"]:
            p["selling_price_tenths"]=49
        self.assertEqual(solve(doc,r,s)["decision"],"hold")

    def test_unavailable_and_partial_forecast_are_not_buys(self):
        doc,r,s = sample()
        doc["roster"][-1]["status"]="i"
        self.assertEqual(solve(doc,r,s)["decision"],"hold")
        doc["roster"][-1]["status"]="a"
        doc["tables"]["player_gameweek"][-1]["coverage"]="pending"
        self.assertEqual(solve(doc,r,s)["decision"],"hold")

    def test_stale_wrong_gameweek_and_chips_rejected(self):
        for update in (dict(gameweek=14),dict(captured_at="2026-12-09T03:00:00Z"),dict(active_chip="wildcard")):
            doc,r,s=sample()
            with self.assertRaises(ValueError):
                solve(doc,r,dict(s,**update))

    def test_club_limit(self):
        doc,r,s = sample()
        doc["roster"][-1]["team_id"] = 1
        for row in doc["tables"]["player_gameweek"]:
            if row["player_id"] == 16:
                row["team_id"]=1
        self.assertEqual({x["out_player_id"] for x in solve(doc,r,s)["transfer_options"]},{3})

    def test_lineup_vs_independent_enumeration(self):
        doc,_,_ = sample()
        roster={p["player_id"]:p for p in doc["roster"]}
        for scale in (1,2,3,-2):
            points={i: ((i*scale)%11)-4 for i in range(1,16)}
            totals=[]
            for xi in combinations(points,11):
                p=[roster[i]["position"] for i in xi]
                if p.count("GK")==1 and p.count("DEF")>=3 and p.count("MID")>=2 and p.count("FWD")>=1:
                    totals.append(sum(points[i] for i in xi)+max(points[i] for i in xi))
            self.assertEqual(lineup(points,roster,points)["captain_adjusted_xpts"],max(totals))

    def test_mismatched_artifact(self):
        doc,r,s=sample()
        with self.assertRaisesRegex(ValueError,"digest"):
            recommend(json.dumps(doc).encode(),dict(r,forecast_sha256="0"*64),s,expected_sha256="a"*64,now=NOW)
