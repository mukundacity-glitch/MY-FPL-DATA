import unittest

try:
    from .market_odds_status import build_status
except ImportError:
    from market_odds_status import build_status


class MarketOddsStatusTests(unittest.TestCase):
    def test_live_forecast_does_not_silently_blend_odds(self):
        status = build_status()
        self.assertIn(status["live_forecast_blend"], ("not_used", "NO_ODDS_API_KEY", "blended"))
        self.assertEqual(status["market_odds_status"], status["live_forecast_blend"])
        self.assertFalse(status["silent_fallback_allowed"])
        if not status["validated_snapshot_present"] and not status["odds_api_key_present"]:
            self.assertEqual(status["live_forecast_blend"], "NO_ODDS_API_KEY")
