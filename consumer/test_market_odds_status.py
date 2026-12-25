import unittest

from market_odds_status import build_status


class MarketOddsStatusTests(unittest.TestCase):
    def test_live_forecast_does_not_silently_blend_odds(self):
        status = build_status()
        self.assertEqual(status["live_forecast_blend"], "not_used")
        self.assertFalse(status["silent_fallback_allowed"])
        self.assertEqual(status["consumer_contract"], "no_live_bookmaker_feed_in_this_contract")
