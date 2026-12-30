"""Test the independent deterministic scorer; no network or publication."""
import gzip
import json
import unittest
from dataclasses import fields
from pathlib import Path

from fpl_vortex_core.contracts.fpl_scoring import FixtureEvents, SEASON, score_fixture

ROOT = Path(__file__).resolve().parents[2]


def events(**updates):
    return FixtureEvents(**{**{f.name: 0 for f in fields(FixtureEvents)}, **updates})


class TestScoring(unittest.TestCase):
    def test_minutes_defcon_per_fixture_not_per_gameweek(self):
        for mins, pts in [(0, 0), (59, 1), (60, 2), (90, 2)]:
            self.assertEqual(score_fixture(SEASON, "DEF", events(minutes=mins))["minutes"], pts)
        for p, n in [("DEF", 10), ("MID", 12), ("FWD", 12)]:
            for count, pts in [(n-1, 0), (n, 2), (3*n, 2)]:
                self.assertEqual(score_fixture(SEASON, p, events(defensive_contribution=count))["defensive_contribution"], pts)
        self.assertEqual(score_fixture(SEASON, "GKP", events(defensive_contribution=12))["defensive_contribution"], 0)

    def test_cards_saves_and_penalties(self):
        e = events(minutes=90, saves=8, penalties_saved=1, penalties_missed=1,
                   own_goals=1, yellow_cards=2, red_cards=1, goals_conceded=5)
        self.assertEqual(sum(score_fixture(SEASON, "GKP", e).values()), 0)
        self.assertEqual(score_fixture(SEASON, "MID", e)["saves"], 2)
        self.assertEqual(score_fixture(SEASON, "MID", e)["goals_conceded"], 0)

    def test_position_awards(self):
        for p, total in [("GKP", 19), ("DEF", 15), ("MID", 11), ("FWD", 9)]:
            e = events(minutes=60, goals_scored=1, clean_sheets=1, assists=1)
            self.assertEqual(sum(score_fixture(SEASON, p, e).values()), total)

    def test_unknown_or_contradictory_inputs_rejected(self):
        for e in [events(minutes=None), events(minutes=91), events(clean_sheets=1, minutes=59),
                  events(yellow_cards=2), events(bonus=4), events(saves=True), events(assists=-1)]:
            with self.assertRaises(ValueError):
                score_fixture(SEASON, "DEF", e)
        for s, p in [("2025-26","DEF"), (SEASON,"coach")]:
            with self.assertRaises(ValueError):
                score_fixture(s, p, events())

    def test_real_archive(self):
        # Post-match labels are intentionally read for scoring, never for fitting.
        # A weekly aggregate cannot stand in for a fixture if two fixtures occurred.
        with gzip.open(ROOT / "independent_data/archive/latest.json.gz", "rt") as src:
            d = json.load(src)
        if d["period"]["season"].replace("–", "-") != SEASON:
            self.skipTest("this scorer is pinned to 2026-27")
        pos_ids = {t["id"]: t["singular_name_short"] for t in d["bootstrap"]["element_types"]}
        positions = {p["id"]: pos_ids[p["element_type"]] for p in d["bootstrap"]["elements"]}
        count = 0
        for gw, packet in d["live"].items():
            for row in packet["elements"]:
                if len(row["explain"]) != 1:
                    continue
                exp = row["explain"][0]["stats"]
                if any(v.get("points_modification", 0) for v in exp):
                    continue  # an external adjustment is not an ordinary event
                official = {s["identifier"]: s for s in exp}
                raw = dict(row["stats"])
                for k in ("yellow_cards", "red_cards", "penalties_missed"):
                    # Sparse, independently awarded events carry their raw count
                    # in value, not points. Other inputs come from fixture stats.
                    if k not in raw:
                        raw[k] = official.get(k, {}).get("value", 0)
                e = FixtureEvents(**{f.name: raw[f.name] for f in fields(FixtureEvents)})
                pts = score_fixture(SEASON, positions[row["id"]], e)
                self.assertEqual(sum(pts.values()), raw["total_points"], (gw, row["id"]))
                self.assertEqual({k:v for k,v in pts.items() if v},
                                 {k:s["points"] for k,s in official.items() if s["points"]},
                                 (gw, row["id"]))
                count += 1
        self.assertGreater(count, 0)


if __name__ == "__main__":
    unittest.main()
