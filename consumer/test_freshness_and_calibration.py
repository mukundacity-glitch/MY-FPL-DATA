import unittest
from datetime import datetime, timedelta, timezone

try:
    from .calibration import MIN_SCORED_GAMEWEEKS, calibration_status, propose_corrections
    from .freshness import classify
except ImportError:
    from calibration import MIN_SCORED_GAMEWEEKS, calibration_status, propose_corrections
    from freshness import classify


class FreshnessAndCalibrationTests(unittest.TestCase):
    def test_retain_last_verified_edition_after_fresh_window(self):
        now = datetime(2026, 12, 25, 18, tzinfo=timezone.utc)
        deadline = now + timedelta(hours=10)
        captured = now - timedelta(hours=13)
        blocked = classify(captured, now, deadline, allow_retain=False)
        retained = classify(captured, now, deadline)
        self.assertEqual(blocked["status"], "unavailable")
        self.assertTrue(retained["retained"])
        self.assertEqual(retained["code"], "STALE_EDITION")
        post = classify(captured, deadline, deadline)
        self.assertTrue(post["retained"])
        self.assertEqual(post["reason"], "post_deadline_retaining_last_verified_edition")
        strict_post = classify(captured, deadline, deadline, allow_retain=False)
        self.assertFalse(strict_post["retained"])

    def test_eight_hour_age_is_still_fresh_for_hub(self):
        now = datetime(2026, 12, 25, 18, tzinfo=timezone.utc)
        state = classify(now - timedelta(hours=8), now, now + timedelta(days=1), allow_retain=True)
        self.assertTrue(state["current"])

    def test_calibration_hook_refuses_two_scored_weeks(self):
        ledger = {"2026-27 GW15": {}, "2026-27 GW16": {}}
        status = calibration_status(ledger)
        self.assertFalse(status["ready"])
        self.assertFalse(status["apply_corrections"])
        self.assertEqual(status["minimum_required"], MIN_SCORED_GAMEWEEKS)
        proposed = propose_corrections(ledger)
        self.assertIsNone(proposed["corrections"])
        ready = propose_corrections({f"GW{i}": {} for i in range(6)})
        self.assertTrue(ready["ready"])
        self.assertFalse(ready["apply_corrections"])
