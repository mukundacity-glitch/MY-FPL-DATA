import json
import os
from pathlib import Path
import tempfile
import unittest

from fpl_vortex_core.team_math.odds_ingest import load_validated_markets
from fpl_vortex_core.team_math.optional_market_blend import maybe_blend_team_table


class OddsIngestTests(unittest.TestCase):
    def test_missing_key_and_snapshot_reports_no_odds_api_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            saved = {name: os.environ.pop(name, None) for name in ("ODDS_API_KEY", "THE_ODDS_API_KEY")}
            try:
                result = load_validated_markets(tmp)
            finally:
                for name, value in saved.items():
                    if value is not None:
                        os.environ[name] = value
            self.assertEqual(result["market_odds_status"], "NO_ODDS_API_KEY")
            self.assertIsNone(result["markets"])
            rows = [dict(fixture_id=7, model_lambda_home=1.2, model_lambda_away=1.1)]
            blended, receipt = maybe_blend_team_table(rows, result["markets"], weight=result["weight"])
            self.assertEqual(blended[0]["model_lambda_home"], 1.2)
            self.assertEqual(receipt["market_odds_status"], "not_used")

    def test_the_odds_api_key_counts_as_present(self):
        with tempfile.TemporaryDirectory() as tmp:
            saved = {name: os.environ.pop(name, None) for name in ("ODDS_API_KEY", "THE_ODDS_API_KEY")}
            os.environ["THE_ODDS_API_KEY"] = "present"
            try:
                result = load_validated_markets(tmp)
            finally:
                os.environ.pop("THE_ODDS_API_KEY", None)
                for name, value in saved.items():
                    if value is not None:
                        os.environ[name] = value
            self.assertEqual(result["market_odds_status"], "not_used")
            self.assertTrue(result["key_present"])

    def test_validated_snapshot_blends_and_invalid_snapshot_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "data/market_odds"
            folder.mkdir(parents=True)
            snapshot = folder / "validated_snapshot.json"
            snapshot.write_text(json.dumps(dict(
                provider="test", observed_at="2026-12-25T12:00:00+00:00",
                fixtures=[dict(fixture_id=7, implied_lambda_home=1.8, implied_lambda_away=0.9)]
            )), encoding="utf-8")
            loaded = load_validated_markets(tmp)
            self.assertEqual(loaded["market_odds_status"], "blended")
            rows = [dict(fixture_id=7, model_lambda_home=1.0, model_lambda_away=1.0)]
            blended, receipt = maybe_blend_team_table(rows, loaded["markets"], weight=loaded["weight"])
            self.assertEqual(receipt["market_odds_status"], "blended")
            self.assertGreater(blended[0]["model_lambda_home"], 1.0)
            snapshot.write_text(json.dumps(dict(fixtures=[dict(fixture_id=7, implied_lambda_home=-1)])),
                                encoding="utf-8")
            rejected = load_validated_markets(tmp)
            self.assertEqual(rejected["market_odds_status"], "not_used")
            self.assertIsNone(rejected["markets"])
