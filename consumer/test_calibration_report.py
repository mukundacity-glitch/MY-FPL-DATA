import unittest

try:
    from .calibration_report import build_report, inventory
except ImportError:
    from calibration_report import build_report, inventory


class CalibrationReportTests(unittest.TestCase):
    def test_inventory_reports_two_paired_weeks_and_refuses_correction(self):
        info = inventory()
        self.assertEqual(info["paired_selected_weeks"], ["2026-27 GW15", "2026-27 GW16"])
        report = build_report()
        self.assertEqual(report["scored_count"], 2)
        self.assertFalse(report["apply_corrections"])
        self.assertFalse(report["calibration"]["ready"])
        self.assertEqual(report["holdout"]["fit_week"], "2026-27 GW15")
        self.assertEqual(report["holdout"]["holdout_week"], "2026-27 GW16")
        self.assertIn("not enough", report["conclusion"].lower())
