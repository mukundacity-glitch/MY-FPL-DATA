"""Exercise explicit model selection through the real forecast validator."""
from datetime import timedelta
import json
import unittest

from consumer.model_selection import validate_model_edition
from consumer.verify_forecast import stamp
try:
    from . import test_verify_forecast
except ImportError:
    import test_verify_forecast


class ModelEditionIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_verify_forecast.ForecastEditionTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.models = {"player_forecast": "VORTEX-V3-LIVE-ROLE-VERIFIED-DEFCON",
                       "team_fdr": "VORTEX-V1-PHASE4-POISSON-CS-FDR"}
        self.fixture.meta["selected_math"] = dict(self.models)
        self.fixture.write()

    def read(self, **overrides):
        options = dict(expected_models=self.models, season="2026-27", gameweek=38,
                       deadline=stamp(self.fixture.meta["target_deadline"]),
                       now=self.fixture.now)
        options.update(overrides)
        return validate_model_edition(self.fixture.root, **options)

    def test_valid_edition_preserves_scope(self):
        receipt = self.read()
        self.assertEqual(receipt["selected_math"], self.models)
        self.assertEqual(receipt["scope"], "verified_live_draft_no_consumer_activation")

    def test_unavailable_model_rejected(self):
        with self.assertRaisesRegex(ValueError, "Requested model unavailable"):
            self.read(expected_models={"player_forecast": "portable-v5"})

    def test_stale_edition_rejected(self):
        receipt = self.read(now=self.fixture.now + timedelta(hours=13))
        self.assertTrue(receipt["freshness"]["retained"])
        self.assertEqual(receipt["freshness"]["code"], "STALE_EDITION")

    def test_wrong_season_gameweek_or_deadline_rejected(self):
        for overrides in ({"season": "2025-26"}, {"gameweek": 37},
                          {"deadline": self.fixture.now + timedelta(days=2)}):
            with self.subTest(overrides=overrides), self.assertRaisesRegex(ValueError, "Wrong"):
                self.read(**overrides)

    def test_missing_target_rejected(self):
        for overrides in ({"season": None}, {"gameweek": True}, {"deadline": None}):
            with self.subTest(overrides=overrides), self.assertRaisesRegex(ValueError, "Explicit"):
                self.read(**overrides)

    def test_tampered_forecast_rejected(self):
        with (self.fixture.root / "current-predictions.json").open("ab") as stream:
            stream.write(b" ")
        with self.assertRaisesRegex(ValueError, "Checksum"):
            self.read()

    def test_mixed_model_receipt_rejected(self):
        path = self.fixture.root / "receipt.json"
        receipt = json.loads(path.read_text())
        receipt["selected_math"]["player_forecast"] = "portable-v5"
        path.write_text(json.dumps(receipt))
        with self.assertRaisesRegex(ValueError, "Receipt mismatch"):
            self.read()
