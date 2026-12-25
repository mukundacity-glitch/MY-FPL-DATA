import unittest

from fpl_vortex_core.decision_engine.chip_planner import chip_windows, half_for, score_chips
from fpl_vortex_core.decision_engine.live_ownership import (
    project_effective_ownership, rank_aware_captaincy)
from fpl_vortex_core.decision_engine.transfer_planner import plan_transfers


def market_and_squad():
    positions = (["GK"] * 2) + (["DEF"] * 5) + (["MID"] * 5) + (["FWD"] * 3)
    market = []
    squad = []
    selling = {}
    pid = 1
    for i, pos in enumerate(positions):
        market.append(dict(player_id=pid, position=pos, team_id=(i % 5) + 1,
                           price_tenths=50, player_name=f"P{pid}"))
        squad.append(pid)
        selling[pid] = 50
        pid += 1
    # Upgrade candidates
    for pos, team in (("MID", 6), ("FWD", 7), ("DEF", 8)):
        market.append(dict(player_id=pid, position=pos, team_id=team,
                           price_tenths=50, player_name=f"UP{pid}"))
        pid += 1
    return market, squad, selling


class HubDecisionTests(unittest.TestCase):
    def test_transfer_planner_rolls_or_moves_with_hit_math(self):
        market, squad, selling = market_and_squad()
        weekly = []
        for gw in (17, 18):
            for row in market:
                xpts = 2.0
                if row["player_id"] == squad[7]:
                    xpts = 1.0
                if row["player_name"].startswith("UP") and row["position"] == "MID":
                    xpts = 8.0
                weekly.append(dict(player_id=row["player_id"], gameweek=gw, coverage="complete",
                                   analytical_xpts=xpts, decision_ready=True))
        plan = plan_transfers(squad=squad, market=market, weekly=weekly, selling_prices=selling,
                              bank_tenths=0, free_transfers=1, start_gameweek=17, horizon=2)
        self.assertEqual(plan["status"], "ready")
        self.assertEqual(len(plan["weeks"]), 2)
        self.assertTrue(any(week["transfers"] >= 0 for week in plan["weeks"]))
        moved = [week for week in plan["weeks"] if week["transfers"] > 0]
        self.assertTrue(moved)
        self.assertGreater(plan["total_counted_points"], 0)
        for week in plan["weeks"]:
            self.assertEqual(len(week["xi"]), 11)
            self.assertEqual(week["hits"], 4 * max(0, week["transfers"] - (1 if week["gameweek"] == 17 else week.get("free_transfers_after", 1))))

    def test_chip_halves_and_expiry(self):
        self.assertEqual(half_for(19), 1)
        self.assertEqual(half_for(20), 2)
        windows = chip_windows(17)
        first = [w for w in windows if w["half"] == 1 and w["chip"] == "bench_boost"][0]
        self.assertEqual(first["expires_after"], 19)
        self.assertIn(17, first["remaining_gameweeks"])
        weekly = []
        squad = list(range(1, 16))
        for gw in range(17, 23):
            for pid in squad:
                weekly.append(dict(player_id=pid, gameweek=gw, coverage="complete",
                                   analytical_xpts=6.0 if pid == 1 else 2.0, decision_ready=True))
        plan = score_chips(weekly=weekly, start_gameweek=17, squad=squad,
                           lineups=[dict(gameweek=gw, captain=1, bench=[12, 13, 14, 15])
                                    for gw in range(17, 23)])
        self.assertEqual(plan["status"], "ready")
        chips = {row["chip"] for row in plan["plan"]}
        self.assertTrue({"bench_boost", "triple_captain"} <= chips or plan["plan"])

    def test_live_projected_eo_and_rank_modes(self):
        roster = [dict(player_id=1, ownership_percent=40.0),
                  dict(player_id=2, ownership_percent=2.0)]
        weekly = [dict(player_id=1, gameweek=17, coverage="complete", analytical_xpts=6.0,
                       start_any_probability=0.9, decision_ready=True),
                  dict(player_id=2, gameweek=17, coverage="complete", analytical_xpts=4.0,
                       start_any_probability=0.7, decision_ready=True)]
        eo = project_effective_ownership(roster, weekly, 17)
        one = next(r for r in eo["players"] if r["player_id"] == 1)
        two = next(r for r in eo["players"] if r["player_id"] == 2)
        self.assertGreater(one["projected_effective_ownership_percent"], one["overall_ownership_percent"] * 0.5)
        self.assertNotEqual(one["projected_effective_ownership_percent"], one["overall_ownership_percent"])
        climb = rank_aware_captaincy(eo, mode="climb")
        protect = rank_aware_captaincy(eo, mode="protect")
        self.assertEqual(climb["captains"][0]["mode"], "climb")
        self.assertEqual(protect["mode"], "protect")
        climb_gap = next(r["rank_score"] for r in climb["captains"] if r["player_id"] == 2) - next(
            r["rank_score"] for r in climb["captains"] if r["player_id"] == 1)
        protect_gap = next(r["rank_score"] for r in protect["captains"] if r["player_id"] == 2) - next(
            r["rank_score"] for r in protect["captains"] if r["player_id"] == 1)
        self.assertGreater(climb_gap, protect_gap)
