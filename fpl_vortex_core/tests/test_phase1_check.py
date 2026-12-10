import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fpl_vortex_core.validation import phase1_check


class FreshReadiness(unittest.TestCase):
    def run_checks(self, *, compare_hash="b", selected_reasons=()):
        common = dict(season="2026-27", gameweek=15, target_deadline="2026-12-12T13:30:00Z")
        selected = dict(**common, reason_codes=list(selected_reasons), sources={
            "bootstrap-static": {"sha256": "a"}, "fixtures": {"sha256": "b"},
        })
        comparison = dict(**common, edition_sha256="mocked", sources={
            "bootstrap": {"sha256": "a"}, "fixtures": {"sha256": compare_hash},
        })
        with (TemporaryDirectory() as tmp,
              patch.object(phase1_check, "coherent_pair", return_value=("official player", "official schedule")),
              patch.object(phase1_check, "verify_selected", return_value=selected),
              patch.object(phase1_check, "compare_fresh", return_value=comparison),
              patch.object(phase1_check, "export_tables", return_value={"tables": {}}),
              patch.object(phase1_check, "assemble", return_value={"publishing_enabled": False,
                                                                 "settings_sha256": "saved"})):
            result = phase1_check.run(".", "bundle", "roster", tmp, expected_sha256="edition")
            receipts = list(Path(tmp).glob("checks/*/receipt.json"))
            self.assertEqual(len(receipts), 1)
            self.assertEqual(json.loads(receipts[0].read_bytes()), result)
            return result

    def test_current_comparison_never_unblocks_selected_historical_model(self):
        result = self.run_checks()
        self.assertEqual(result["status"], "blocked")
        self.assertFalse(result["production_release_enabled"])
        self.assertIn("selected_v3_not_regenerated", result["reason_codes"])

    def test_preserves_provenance_and_refuses_mixed_capture(self):
        result = self.run_checks(selected_reasons=["forecast_too_old"])
        self.assertIn("forecast_too_old", result["reason_codes"])
        with self.assertRaisesRegex(ValueError, "different official captures"):
            self.run_checks(compare_hash="other")


    def test_exhausted_official_timeout_writes_blocked_receipt(self):
        from contextlib import redirect_stdout
        import io
        import sys
        from urllib.error import URLError

        with TemporaryDirectory() as temp, patch.object(sys, "argv", ["phase1_check", "--bundle", "bundle",
                  "--roster", "roster", "--sha256", "edition", "--output", temp]), \
             patch.object(phase1_check, "run", side_effect=URLError(TimeoutError())), \
             redirect_stdout(io.StringIO()) as output:
            self.assertEqual(phase1_check.main(), 2)
            result = json.loads(output.getvalue())
            self.assertEqual(result["reason_codes"], ["official_source_unavailable"])
            self.assertFalse(result["production_release_enabled"])
            receipts = list(Path(temp).glob("checks/*/receipt.json"))
            self.assertEqual(len(receipts), 1)
            self.assertEqual(json.loads(receipts[0].read_bytes()), result)


class RealComparisonTables(unittest.TestCase):
    def test_real_official_capture_roundtrips_and_wrong_digest_fails(self):
        import os
        from shutil import copyfile
        from fpl_vortex_core.publishing.comparison_tables import export_tables
        origin = os.environ.get("FPL_PHASE1_COMPARISON_BUNDLE")
        if not origin:
            self.skipTest("requires the authorized current FPL comparison bundle")
        source = Path(origin)
        with TemporaryDirectory() as tmp:
            copyfile(source / "research.json", Path(tmp) / "research.json")
            report = export_tables(tmp, expected_sha256=source.name)
            self.assertFalse(report["production_release_enabled"])
            self.assertEqual(report["tables"]["generic_free_hit"]["rows"], 15)
            self.assertGreater(report["tables"]["player_gameweek"]["rows"], 0)
            self.assertGreater(report["tables"]["team_fixture"]["rows"], 0)
            with (Path(tmp) / "research.json").open("ab") as handle:
                handle.write(b" ")
            with self.assertRaisesRegex(ValueError, "failed its digest"):
                export_tables(tmp, expected_sha256=source.name)
