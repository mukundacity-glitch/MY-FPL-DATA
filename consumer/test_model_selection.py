import unittest
from consumer.model_selection import require_models


class ModelSelectionTests(unittest.TestCase):
    def setUp(self):
        self.receipt = {"scope": "verified_live_draft_no_consumer_activation",
                        "selected_math": {"player_forecast": "VORTEX-V3-LIVE-ROLE-VERIFIED-DEFCON",
                                          "team_fdr": "VORTEX-V1-PHASE4-POISSON-CS-FDR"}}

    def test_exact_match_preserves_receipt_and_scope(self):
        self.assertIs(require_models(self.receipt, dict(self.receipt["selected_math"])), self.receipt)
        self.assertEqual(self.receipt["scope"], "verified_live_draft_no_consumer_activation")

    def test_no_substitution(self):
        with self.assertRaisesRegex(ValueError, "Requested model unavailable"):
            require_models(self.receipt, {"player_forecast": "portable-v5"})

    def test_partial_match_does_not_pass(self):
        with self.assertRaises(ValueError):
            require_models(self.receipt, {"player_forecast": self.receipt["selected_math"]["player_forecast"],
                                          "team_fdr": "other"})

    def test_empty_selection_rejected(self):
        for value in ({}, None, []):
            with self.subTest(value=value), self.assertRaises(ValueError):
                require_models(self.receipt, value)

    def test_missing_model_metadata_rejected(self):
        with self.assertRaises(ValueError):
            require_models({}, {"player_forecast": "anything"})

    def test_unknown_role_rejected(self):
        with self.assertRaises(ValueError):
            require_models(self.receipt, {"version": "v3"})

    def test_invalid_ids_rejected(self):
        for value in (None, 3, "", " v3", "v3 "):
            with self.subTest(value=value), self.assertRaises(ValueError):
                require_models(self.receipt, {"player_forecast": value})


if __name__ == "__main__":
    unittest.main()
