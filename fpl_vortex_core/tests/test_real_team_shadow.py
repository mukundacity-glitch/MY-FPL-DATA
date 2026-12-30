"""The real archive flows into typed shadow tables without fabricating player outputs."""
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from fpl_vortex_core.publishing.bundle import verify_bundle
from fpl_vortex_core.publishing.team_shadow import export_archived_team
from test_fdr_archive_integration import ROOT, ARCHIVE, PIN


@skipUnless(all(importlib.util.find_spec(m) for m in ("numpy", "scipy", "pyarrow")),
            "requires numerical and Parquet extras")
class RealTeamShadowTests(TestCase):
    def test_actual_team_bundle_can_be_read_and_has_no_fake_player_tables(self):
        if hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() != PIN:
            self.skipTest("Pinned archive unavailable")
        with TemporaryDirectory() as tmp:
            built = export_archived_team(ROOT, ARCHIVE, PIN, tmp, generated_at="2026-12-08T22:00:00Z")
            schema = json.loads((ROOT / "schemas/master_forecast.schema.json").read_bytes())
            data = verify_bundle(built, schema)
            self.assertEqual(len(data["fixtures"]), 10)
            self.assertEqual(len(data["team_fixture_forecasts"]), 20)
            self.assertFalse(data["player_fixture_forecasts"])
            self.assertEqual(data["quality"]["decision_status"], "blocked")
            self.assertEqual(data["forecast_mode"], "historical_replay")
            self.assertEqual(data["sources"][0]["sha256"], PIN)
            self.assertEqual(data["team_fixture_forecasts"][0]["fixture_id"], 141)
            # A valid JSON receipt is insufficient if the process subsequently aborts.
            for _ in range(3):
                check = subprocess.run(
                    [sys.executable, "-m", "fpl_vortex_core.shadow", "verify", "--schema",
                     str(ROOT / "schemas/master_forecast.schema.json"), "--bundle", str(built)],
                    cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT / "fpl_vortex_core/src")},
                    capture_output=True, text=True, timeout=30,
                )
                self.assertEqual(check.returncode, 0, check.stderr)
                self.assertEqual(json.loads(check.stdout)["snapshot_sha256"], built.name)
