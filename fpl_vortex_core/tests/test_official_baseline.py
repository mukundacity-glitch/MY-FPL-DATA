import hashlib
import json
import unittest
from fpl_vortex_core.adapters.official_baseline import OfficialBaseline


class BaselineTests(unittest.TestCase):
    def setUp(self):
        self.evidence = dict(evidence_class="point_in_time", observed_at="2026-12-05T10:00:00Z",
                             effective_at="2026-12-05T09:00:00Z", payload=dict(
                                 target_deadline="2026-12-05T11:00:00Z", target_gameweek=14,
                                 archived_ep_next=[dict(player_id=2, gameweek=14, ep_next="3.2"),
                                                   dict(player_id=1, gameweek=14, ep_next=0),
                                                   dict(player_id=3, gameweek=14, ep_next=None)]))

    def sign(self):
        raw = json.dumps(self.evidence["payload"], sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        self.evidence["sha256"] = hashlib.sha256(raw).hexdigest()

    def predict(self):
        self.sign()
        return OfficialBaseline().predict(self.evidence)

    def test_exact_values_sorted_and_null_excluded(self):
        self.assertEqual(self.predict(), [dict(player_id=1, gameweek=14, xpts=0.0),
                                          dict(player_id=2, gameweek=14, xpts=3.2)])

    def test_modified_payload(self):
        self.sign()
        self.evidence["payload"]["target_gameweek"] = 15
        with self.assertRaisesRegex(ValueError, "checksum"):
            OfficialBaseline().predict(self.evidence)

    def test_deadline_equality(self):
        self.evidence["observed_at"] = "2026-12-05T11:00:00Z"
        with self.assertRaisesRegex(ValueError, "pre-deadline"): self.predict()

    def test_effective_after_observed(self):
        self.evidence["effective_at"] = "2026-12-05T10:30:00Z"
        with self.assertRaisesRegex(ValueError, "pre-deadline"): self.predict()

    def test_reconstructed_rejected(self):
        self.evidence["evidence_class"] = "reconstructed"
        with self.assertRaisesRegex(ValueError, "Unverified"): self.predict()

    def test_duplicate_even_when_null(self):
        self.evidence["payload"]["archived_ep_next"][2]["player_id"] = 1
        with self.assertRaisesRegex(ValueError, "duplicate"): self.predict()

    def test_mixed_gameweeks(self):
        self.evidence["payload"]["archived_ep_next"][0]["gameweek"] = 15
        with self.assertRaisesRegex(ValueError, "Mixed"): self.predict()

    def test_invalid_ep_next(self):
        for value in (True, "NaN", "inf"):
            with self.subTest(value=value):
                self.evidence["payload"]["archived_ep_next"][0]["ep_next"] = value
                with self.assertRaises(ValueError): self.predict()

    def test_empty_predictions(self):
        self.evidence["payload"]["archived_ep_next"] = []
        with self.assertRaisesRegex(ValueError, "No eligible"): self.predict()
