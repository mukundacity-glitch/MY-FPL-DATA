import gzip
import json
from pathlib import Path
import tempfile
import unittest

try:
    from .calibration import MIN_SCORED_GAMEWEEKS
    from .calibration_report import build_report, inventory, ROOT
except ImportError:
    from calibration import MIN_SCORED_GAMEWEEKS
    from calibration_report import build_report, inventory, ROOT


class CalibrationReportTests(unittest.TestCase):
    @staticmethod
    def write(root, relative, data):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(gzip.compress(json.dumps(data).encode()))

    def assert_report(self, root, expected_pairs, expected_scored):
        info = inventory(root)
        report = build_report(root)
        self.assertEqual(info["paired_selected_weeks"], expected_pairs)
        self.assertEqual(report["inventory"], info)
        self.assertEqual(report["scored_selected_weeks"], expected_scored)
        self.assertEqual(report["scored_count"], len(expected_scored))
        self.assertEqual(report["minimum_required_to_apply"], MIN_SCORED_GAMEWEEKS)
        self.assertEqual(report["calibration"]["ready"],
                         len(expected_scored) >= MIN_SCORED_GAMEWEEKS)
        self.assertFalse(report["apply_corrections"])
        self.assertFalse(report["calibration"]["apply_corrections"])
        holdout = report["holdout"]
        if len(expected_scored) < 2:
            self.assertEqual(holdout["status"], "insufficient_paired_weeks")
            self.assertIsNone(holdout["fit_week"])
            self.assertIsNone(holdout["holdout_week"])
        else:
            self.assertEqual(holdout["status"], "diagnostic_only_not_applied")
            self.assertEqual(holdout["fit_week"], expected_scored[0])
            self.assertEqual(holdout["holdout_week"], expected_scored[-1])
        if len(expected_scored) < MIN_SCORED_GAMEWEEKS:
            self.assertIn("not enough", report["conclusion"].lower())
            self.assertIn(str(len(expected_scored)), report["conclusion"])
        else:
            self.assertIn("do not apply automatically", report["conclusion"])

    def test_inventory_grows_without_hardcoded_weeks(self):
        # Synthetic point-in-time archives; no calls to a changing live API.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            season = "2098-99"
            self.write(root, "exports/metrics_current/current-predictions.json.gz",
                       {"roster": [{"player_id": 1, "player_code": 100}],
                        "player_history": []})
            selected = "forecast_archive/selected"
            settlements = "forecast_archive/settlements"
            # An unmatched future forecast and an unmatched past settlement.
            self.write(root, f"{selected}/{season}/gw38.json.gz", {"payload": {}})
            self.write(root, f"{settlements}/{season}/gw01.json.gz", {"payload": {}})
            expected = []
            self.assert_report(root, expected, expected)
            # Advance from zero to more than the calibration threshold.
            for gw in range(10, 10 + MIN_SCORED_GAMEWEEKS + 1):
                file = f"{season}/gw{gw:02d}.json.gz"
                self.write(root, f"{selected}/{file}", {"payload": {"players": [
                    {"player_id": 1, "gameweek": gw, "analytical_xpts": 5,
                     "position": "MID", "expected_minutes": 80}]}})
                # A selected forecast alone must not count as a settled week.
                self.assert_report(root, expected, expected)
                self.write(root, f"{settlements}/{file}", {"payload": {"players": [
                    {"player_id": 1, "total_points": 6, "minutes": 90}]}})
                expected.append(f"{season} GW{gw:02d}")
                self.assert_report(root, expected, expected)
            # A paired file with no matching, scoreable players is not evidence.
            self.write(root, f"{selected}/{season}/gw37.json.gz",
                       {"payload": {"players": []}})
            self.write(root, f"{settlements}/{season}/gw37.json.gz",
                       {"payload": {"players": []}})
            self.assert_report(root, expected + [f"{season} GW37"], expected)

    def test_repository_archive_inventory_matches_current_files(self):
        selected = {p.relative_to(ROOT / "forecast_archive/selected")
                    for p in (ROOT / "forecast_archive/selected").glob("*/gw*.json.gz")}
        settled = {p.relative_to(ROOT / "forecast_archive/settlements")
                   for p in (ROOT / "forecast_archive/settlements").glob("*/gw*.json.gz")}
        paired = sorted(f"{p.parent.name} {p.name.split('.')[0].upper()}"
                        for p in selected & settled)
        report = build_report(ROOT)
        scored = report["scored_selected_weeks"]
        self.assertEqual(scored, sorted(set(scored)))
        self.assertTrue(set(scored) <= set(paired))
        self.assert_report(ROOT, paired, scored)
