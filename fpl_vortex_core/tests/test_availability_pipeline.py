import ast
import unittest
from datetime import datetime, timezone
from pathlib import Path

from fpl_vortex_core.ingestion.team_news import (
    blend_player_signals, build_name_index, collect_team_news, resolve_mention)
from fpl_vortex_core.player_math.availability_pipeline import apply_availability_pipeline
from fpl_vortex_core.player_math.return_dates import (
    doubt_decay, fixture_availability, parse_news_return)
from fpl_vortex_core.publishing.hub_enrichment import enrich_edition

ROOT = Path(__file__).resolve().parents[2]
PROD_FILES = [
    ROOT / "fpl_vortex_core/src/fpl_vortex_core/player_math/return_dates.py",
    ROOT / "fpl_vortex_core/src/fpl_vortex_core/player_math/availability_pipeline.py",
    ROOT / "fpl_vortex_core/src/fpl_vortex_core/ingestion/team_news.py",
]


def _player(**kwargs):
    row = dict(player_id=1, player_code=101, team_id=1, team_name="ClubA",
               player_name="Alpha", first_name="Ann", second_name="Alpha",
               position="FWD", status="a", chance_of_playing_next_round=100,
               starts=12, minutes=1000, news="", yellow_cards=0,
               penalties_order=None, corners_and_indirect_freekicks_order=None,
               direct_freekicks_order=None)
    row.update(kwargs)
    return row


def _fixture_row(player, *, fixture_id=10, gameweek=17, minutes=80.0, start=0.90):
    appear = min(1.0, start + 0.05)
    p60 = min(start, 0.82)
    return dict(
        player_id=player["player_id"], fixture_id=fixture_id, gameweek=gameweek,
        team_id=player["team_id"], position=player["position"],
        player_name=player["player_name"], kickoff_time="2026-12-26T15:00:00Z",
        availability_probability=1.0 if player["status"] == "a" else 0.0,
        start_probability=start if player["status"] == "a" else 0.0,
        appearance_probability=appear if player["status"] == "a" else 0.0,
        sixty_minute_probability=p60 if player["status"] == "a" else 0.0,
        expected_minutes=minutes if player["status"] == "a" else 0.0,
        npxg_per90=0.40, xa_per90=0.18, expected_goals=0.35, expected_assists=0.16,
        expected_nonpenalty_goals=0.32, expected_penalty_goals=0.03,
        goal_points=1.4, assist_points=0.48, fixture_expected_points=5.0,
        analytical_xpts=5.0, appearance_points=1.8, decision_ready=True,
        penalty_order=player.get("penalty_order"),
        card_probability=0.12, status=player["status"],
        chance_of_playing_next_round=player["chance_of_playing_next_round"],
    )


class ReturnDateParserTests(unittest.TestCase):
    as_of = datetime(2026, 12, 25, tzinfo=timezone.utc)

    def test_parses_day_month_and_year_rollover(self):
        parsed = parse_news_return("Thigh injury - Expected back 30 Dec", self.as_of)
        self.assertEqual(parsed["return_date"], "2026-12-30")
        january = parse_news_return("Hamstring injury - Expected back 06 Jan", self.as_of)
        self.assertEqual(january["return_date"], "2027-01-06")
        short = parse_news_return("Expected back 6 Jan", self.as_of)
        self.assertEqual(short["return_date"], "2027-01-06")
        window = parse_news_return("Expected back mid-Jan", self.as_of)
        self.assertEqual(window["return_date"], "2027-01-15")
        late = parse_news_return("Expected back late Jan", self.as_of)
        self.assertEqual(late["return_date"], "2027-01-25")
        early = parse_news_return("Expected back early Feb", self.as_of)
        self.assertEqual(early["return_date"], "2027-02-05")
        unknown = parse_news_return("Knee injury - Unknown return date", self.as_of)
        self.assertTrue(unknown["unknown"])
        suspended = parse_news_return("Suspended until 30 Dec", self.as_of)
        self.assertEqual(suspended["return_date"], "2026-12-30")
        self.assertTrue(suspended["suspension"])

    def test_injured_player_zero_until_return_then_ramps(self):
        player = _player(status="i", chance_of_playing_next_round=0,
                         news="Thigh injury - Expected back 30 Dec")
        before = fixture_availability(
            player, kickoff="2026-12-26T15:00:00Z", as_of=self.as_of,
            start_gameweek=17, gameweek=17)
        self.assertEqual(before["availability"], 0.0)
        on_return = fixture_availability(
            player, kickoff="2026-12-30T15:00:00Z", as_of=self.as_of,
            start_gameweek=17, gameweek=18)
        self.assertGreater(on_return["availability"], 0.7)
        self.assertLess(on_return["availability"], 1.0)
        later = fixture_availability(
            player, kickoff="2027-01-20T15:00:00Z", as_of=self.as_of,
            start_gameweek=17, gameweek=21)
        self.assertGreaterEqual(later["availability"], 0.99)

    def test_suspension_full_return_on_or_after_date(self):
        player = _player(status="s", chance_of_playing_next_round=0,
                         news="Suspended until 30 Dec")
        before = fixture_availability(
            player, kickoff="2026-12-27T14:00:00Z", as_of=self.as_of,
            start_gameweek=17, gameweek=17)
        self.assertEqual(before["availability"], 0.0)
        after = fixture_availability(
            player, kickoff="2026-12-30T19:00:00Z", as_of=self.as_of,
            start_gameweek=17, gameweek=18)
        self.assertEqual(after["availability"], 1.0)

    def test_doubt_applies_immediately_then_decays(self):
        self.assertAlmostEqual(doubt_decay(0.25, 0), 0.25)
        self.assertGreater(doubt_decay(0.25, 1), 0.50)
        self.assertGreater(doubt_decay(0.25, 2), doubt_decay(0.25, 1))
        self.assertAlmostEqual(doubt_decay(0.25, 3), 1.0)
        player = _player(status="d", chance_of_playing_next_round=25,
                         news="Knee injury - 25% chance of playing")
        gw17 = fixture_availability(
            player, kickoff="2026-12-26T15:00:00Z", as_of=self.as_of,
            start_gameweek=17, gameweek=17)
        gw18 = fixture_availability(
            player, kickoff="2026-12-30T15:00:00Z", as_of=self.as_of,
            start_gameweek=17, gameweek=18)
        gw20 = fixture_availability(
            player, kickoff="2027-01-07T15:00:00Z", as_of=self.as_of,
            start_gameweek=17, gameweek=20)
        self.assertAlmostEqual(gw17["availability"], 0.25)
        self.assertGreater(gw18["availability"], gw17["availability"])
        self.assertGreater(gw20["availability"], gw18["availability"])
        for chance in (50, 75):
            doubted = _player(status="d", chance_of_playing_next_round=chance,
                              news=f"Knock - {chance}% chance of playing")
            immediate = fixture_availability(
                doubted, kickoff="2026-12-26T15:00:00Z", as_of=self.as_of,
                start_gameweek=17, gameweek=17)
            later = fixture_availability(
                doubted, kickoff="2027-01-07T15:00:00Z", as_of=self.as_of,
                start_gameweek=17, gameweek=20)
            self.assertAlmostEqual(immediate["availability"], chance / 100.0)
            self.assertGreater(later["availability"], immediate["availability"])

    def test_yellow_card_cliff_creates_next_gw_ban_risk(self):
        player = _player(status="a", yellow_cards=4, news="")
        current = fixture_availability(
            player, kickoff="2026-12-26T15:00:00Z", as_of=self.as_of,
            start_gameweek=17, gameweek=17, yellows=4, card_probability=0.20)
        nxt = fixture_availability(
            player, kickoff="2026-12-30T15:00:00Z", as_of=self.as_of,
            start_gameweek=17, gameweek=18, yellows=4, card_probability=0.20)
        self.assertEqual(current["availability"], 1.0)
        self.assertLess(nxt["availability"], 1.0)
        self.assertEqual(nxt["yellow_reason"], "yellow_card_ban_risk")
        served = fixture_availability(
            _player(status="a", yellow_cards=5, news=""),
            kickoff="2026-12-26T15:00:00Z", as_of=self.as_of,
            start_gameweek=17, gameweek=17, yellows=5)
        self.assertEqual(served["availability"], 1.0)


class RoleRedistributionTests(unittest.TestCase):
    def _doc(self):
        starter = _player(player_id=1, player_name="Starter", second_name="Starter",
                          status="i", chance_of_playing_next_round=0, starts=14,
                          minutes=1200, news="Hamstring injury - Expected back 30 Dec",
                          position="DEF")
        backup = _player(player_id=2, player_name="Backup", second_name="Backup",
                         first_name="Ben", status="a", starts=3, minutes=280,
                         position="DEF")
        keeper = _player(player_id=3, player_name="Keeper", second_name="Keeper",
                         position="GK", starts=16, minutes=1440)
        other = _player(player_id=4, player_name="Mid", second_name="Mid",
                        position="MID", starts=15, minutes=1300)
        roster = [starter, backup, keeper, other]
        fixtures = [
            _fixture_row(starter, minutes=0.0, start=0.0),
            _fixture_row(backup, minutes=18.0, start=0.12),
            _fixture_row(keeper, minutes=90.0, start=0.98),
            _fixture_row(other, minutes=82.0, start=0.88),
        ]
        # Give the injured starter a healthy historical role via season usage.
        fixtures[0]["availability_probability"] = 0.0
        weekly = [dict(player_id=p["player_id"], gameweek=17, coverage="complete",
                       fixture_count=1, expected_minutes=0.0, analytical_xpts=0.0,
                       start_any_probability=0.0) for p in roster]
        return dict(
            metadata=dict(start_gameweek=17, calculated_at="2026-12-25T12:00:00Z",
                          review_gameweek=16, settled_history_gameweeks=list(range(1, 17))),
            roster=roster,
            teams=[dict(id=1, name="ClubA", short_name="CLA")],
            tables=dict(
                player_fixture=fixtures,
                player_gameweek=weekly,
                team_fixture=[dict(fixture_id=10, gameweek=17, kickoff_time="2026-12-26T15:00:00Z",
                                   home_team_id=1, away_team_id=2)],
            ),
        )

    def test_backup_gains_start_probability_and_minutes(self):
        doc = self._doc()
        apply_availability_pipeline(doc, collect_news=False)
        rows = {r["player_id"]: r for r in doc["tables"]["player_fixture"]}
        self.assertEqual(rows[1]["availability_probability"], 0.0)
        self.assertEqual(rows[1]["expected_minutes"], 0.0)
        self.assertEqual(rows[1]["analytical_xpts"], 0.0)
        self.assertGreater(rows[2]["start_probability"], 0.12)
        self.assertGreater(rows[2]["expected_minutes"], 18.0)
        self.assertTrue(rows[2]["who_benefits"])
        meta = doc["metadata"]["availability_pipeline"]
        self.assertGreaterEqual(meta["who_benefits_count"], 1)
        start_sum = sum(r["start_probability"] for r in rows.values())
        self.assertLessEqual(rows[3]["start_probability"], 1.0)
        self.assertLessEqual(start_sum, 11.4)

    def test_injured_player_recovers_after_return_date(self):
        doc = self._doc()
        later = []
        for row in doc["tables"]["player_fixture"]:
            item = dict(row)
            item["gameweek"] = 18
            item["fixture_id"] = 20
            item["kickoff_time"] = "2026-12-30T15:00:00Z"
            later.append(item)
        doc["tables"]["player_fixture"].extend(later)
        doc["tables"]["team_fixture"].append(
            dict(fixture_id=20, gameweek=18, kickoff_time="2026-12-30T15:00:00Z",
                 home_team_id=1, away_team_id=2))
        apply_availability_pipeline(doc, collect_news=False)
        gw18 = [r for r in doc["tables"]["player_fixture"]
                if r["player_id"] == 1 and r["gameweek"] == 18][0]
        self.assertGreater(gw18["availability_probability"], 0.7)
        self.assertGreater(gw18["expected_minutes"], 40.0)
        self.assertGreater(gw18["start_probability"], 0.4)


class TeamNewsTests(unittest.TestCase):
    def test_resolver_handles_accents_and_skips_ambiguous_surnames(self):
        roster = [
            _player(player_id=1, player_name="Nunez", first_name="Darwin",
                    second_name="Núñez", team_id=1),
            _player(player_id=2, player_name="Silva", first_name="Bernardo",
                    second_name="Silva", team_id=1),
            _player(player_id=3, player_name="Silva", first_name="Thiago",
                    second_name="Silva", team_id=2),
        ]
        teams = [dict(id=1, name="ClubA", short_name="CLA"),
                 dict(id=2, name="ClubB", short_name="CLB")]
        index = build_name_index(roster, teams)
        hit = resolve_mention("Darwin Nunez", "Darwin Nunez injury update", index)
        self.assertEqual(hit["status"], "resolved")
        self.assertEqual(hit["player_id"], 1)
        ambiguous = resolve_mention("Silva", "Silva fitness doubt", index)
        self.assertEqual(ambiguous["status"], "unresolved")
        clubbed = resolve_mention("Silva", "ClubB Silva fitness doubt", index)
        self.assertEqual(clubbed["status"], "resolved")
        self.assertEqual(clubbed["player_id"], 3)

    def test_rumour_discounts_but_does_not_zero_healthy_player(self):
        blended = blend_player_signals([
            dict(player_id=9, source="bbc_sport_football", headline_or_issue="fitness doubt",
                 severity="medium", confidence=0.4, timestamp=None, expected_return=None,
                 delta_start_prob=-0.08),
        ], official_status="a", official_availability=1.0)
        factor = blended[9]["factor"]
        self.assertLess(factor, 1.0)
        self.assertGreaterEqual(factor, 0.35)
        self.assertGreater(factor, 0.0)

    def test_offline_collector_is_noop(self):
        def boom(url, timeout=6):
            raise TimeoutError("offline")
        roster = [_player()]
        report = collect_team_news(roster, [dict(id=1, name="ClubA")], fetch=boom)
        self.assertEqual(report["status"], "offline")
        self.assertEqual(report["signals"], [])
        doc = dict(
            metadata=dict(start_gameweek=17, calculated_at="2026-12-25T12:00:00Z"),
            roster=roster,
            teams=[dict(id=1, name="ClubA")],
            tables=dict(player_fixture=[_fixture_row(roster[0])],
                        player_gameweek=[dict(player_id=1, gameweek=17, coverage="complete",
                                              fixture_count=1, expected_minutes=80.0)],
                        team_fixture=[dict(fixture_id=10, kickoff_time="2026-12-26T15:00:00Z")]),
        )
        apply_availability_pipeline(doc, collect_news=True, news_collector=collect_team_news,
                                    news_fetch=boom)
        row = doc["tables"]["player_fixture"][0]
        self.assertGreater(row["start_probability"], 0.7)
        self.assertEqual(row["news_signals"], [])

    def test_rss_signal_resolves_without_zeroing(self):
        rss = b"""<?xml version="1.0"?><rss><channel>
        <item><title>ClubA Alpha ruled out of weekend fixture</title>
        <description>Alpha injury blow</description>
        <pubDate>Fri, 25 Dec 2026 10:00:00 GMT</pubDate></item>
        </channel></rss>"""

        def fake(url, timeout=6):
            return rss

        roster = [_player(player_id=4, player_name="Alpha", second_name="Alpha",
                          first_name="Ann", team_id=1, status="a")]
        report = collect_team_news(
            roster, [dict(id=1, name="ClubA", short_name="CLA")],
            sources=[dict(id="test_feed", url="https://example.test/rss",
                          weight=0.7, kind="rss", tier="beat")],
            fetch=fake, as_of="2026-12-25T12:00:00Z")
        self.assertTrue(report["signals"])
        blended = blend_player_signals(report["signals"], official_status="a",
                                       official_availability=1.0)
        self.assertGreaterEqual(blended[4]["factor"], 0.35)
        self.assertLess(blended[4]["factor"], 1.0)


class ProductionHardcodingTests(unittest.TestCase):
    def test_production_modules_have_no_hardcoded_club_or_player_overrides(self):
        banned = ("saka", "arsenal", "lindelof", "kelleher", "salah", "haaland")
        for path in PROD_FILES:
            text = path.read_text(encoding="utf-8").lower()
            for token in banned:
                self.assertNotIn(token, text, path.name)
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    self.assertNotIn("override_player", node.value.lower())


class EnrichmentIntegrationTests(unittest.TestCase):
    def test_enrich_zeros_injured_xpts_in_affected_gameweek(self):
        starter = _player(player_id=1, status="i", chance_of_playing_next_round=0,
                          news="Thigh injury - Expected back 30 Dec", starts=14,
                          minutes=1200, position="FWD")
        backup = _player(player_id=2, player_name="Backup", second_name="Backup",
                         position="FWD", starts=2, minutes=160)
        doc = dict(
            metadata=dict(start_gameweek=17, calculated_at="2026-12-25T12:00:00Z",
                          review_gameweek=16),
            roster=[dict(starter, ownership_percent=20.0),
                    dict(backup, ownership_percent=2.0)],
            tables=dict(
                player_fixture=[
                    dict(_fixture_row(starter), appearance_probability=0.0,
                         start_probability=0.0, sixty_minute_probability=0.0,
                         expected_minutes=0.0, fixture_expected_points=0.0,
                         analytical_xpts=0.0, expected_goals=0.0, expected_assists=0.0,
                         clean_sheet_earning_probability=0.0, defcon_probability=0.0,
                         bonus_1_probability=0.0, bonus_2_probability=0.0,
                         bonus_3_probability=0.0),
                    dict(_fixture_row(backup, minutes=20.0, start=0.15),
                         clean_sheet_earning_probability=0.1, defcon_probability=0.1,
                         bonus_1_probability=0.02, bonus_2_probability=0.02,
                         bonus_3_probability=0.02),
                ],
                player_gameweek=[
                    dict(player_id=1, gameweek=17, coverage="complete", fixture_count=1,
                         expected_minutes=0.0, analytical_xpts=0.0, gameweek_expected_points=0.0,
                         start_any_probability=0.0),
                    dict(player_id=2, gameweek=17, coverage="complete", fixture_count=1,
                         expected_minutes=20.0, analytical_xpts=2.0, gameweek_expected_points=2.0,
                         start_any_probability=0.15),
                ],
                team_fixture=[dict(fixture_id=10, gameweek=17, home_team_id=1, away_team_id=2,
                                   kickoff_time="2026-12-26T15:00:00Z",
                                   model_lambda_home=1.4, model_lambda_away=1.1,
                                   home_clean_sheet_probability=0.33,
                                   away_clean_sheet_probability=0.25,
                                   home_attack_strength=1.1, home_defensive_weakness=0.9,
                                   away_attack_strength=1.0, away_defensive_weakness=1.0)],
            ),
            decisions={},
        )
        enrich_edition(doc)
        injured = doc["tables"]["player_fixture"][0]
        self.assertEqual(injured["expected_minutes"], 0.0)
        self.assertEqual(injured["analytical_xpts"], 0.0)
        self.assertIn("availability_pipeline", doc["metadata"])


if __name__ == "__main__":
    unittest.main()
