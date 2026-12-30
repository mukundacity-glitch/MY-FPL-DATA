import unittest

from fpl_vortex_core.publishing.hub_enrichment import enrich_edition


class HubEnrichmentTests(unittest.TestCase):
    def test_enrich_repairs_and_publishes_distributions(self):
        doc = dict(
            metadata=dict(start_gameweek=17),
            roster=[dict(player_id=1, ownership_percent=12.0, team_id=1, position="MID")],
            tables=dict(
                player_fixture=[dict(player_id=1, fixture_id=1, gameweek=17, position="MID",
                                     appearance_probability=1.0, start_probability=0.69,
                                     sixty_minute_probability=0.79, expected_minutes=66.0,
                                     expected_goals=0.3, expected_assists=0.2,
                                     fixture_expected_points=5.0, analytical_xpts=5.0,
                                     clean_sheet_earning_probability=0.2, defcon_probability=0.1,
                                     bonus_1_probability=0.05, bonus_2_probability=0.03,
                                     bonus_3_probability=0.02)],
                player_gameweek=[dict(player_id=1, gameweek=17, coverage="complete",
                                      fixture_count=1, expected_minutes=66.0,
                                      analytical_xpts=5.0, gameweek_expected_points=5.0,
                                      start_any_probability=0.69)],
                team_fixture=[dict(fixture_id=1, gameweek=17, home_team_id=1, away_team_id=2,
                                   model_lambda_home=1.4, model_lambda_away=1.1,
                                   home_clean_sheet_probability=0.33,
                                   away_clean_sheet_probability=0.25,
                                   home_attack_strength=1.1, home_defensive_weakness=0.9,
                                   away_attack_strength=1.0, away_defensive_weakness=1.0)],
            ),
            decisions={},
        )
        enrich_edition(doc)
        fixture = doc["tables"]["player_fixture"][0]
        weekly = doc["tables"]["player_gameweek"][0]
        self.assertLessEqual(fixture["sixty_minute_probability"], fixture["start_probability"])
        self.assertTrue(fixture["decision_ready"])
        self.assertIsNotNone(weekly["p50_points"])
        self.assertIsNotNone(weekly["p_10plus"])
        self.assertIn("chip_timing", doc["decisions"])
        self.assertIn("projected_effective_ownership", doc["decisions"])
        self.assertEqual(doc["metadata"]["minutes_coherence"]["blocked_count"], 0)
        self.assertIsNotNone(fixture["minutes_bins"])
        self.assertAlmostEqual(sum(fixture["minutes_bins"].values()), 1.0, places=9)
        self.assertIn("price_change_signal", doc["roster"][0])
        self.assertEqual(doc["tables"]["team_fixture"][0]["dixon_coles_applied"], True)
        self.assertAlmostEqual(sum(s["weight"] for s in doc["scenarios"]["scenarios"]), 1.0, places=9)
