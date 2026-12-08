"""Real archived input and the original SciPy strength model, not a mock or a backtest."""
import importlib.util
from pathlib import Path
import unittest

from fpl_vortex_core.adapters.fdr_archive import run_archived_fdr, fdr_archive_evidence

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / "independent_data/archive/latest.json.gz"
PIN = "4a18831a1d109ef92b549223c6ef0f06776fa1d0d45b56460041104096d4b707"


class ArchivedFdrIntegrationTests(unittest.TestCase):
    def test_bad_digest_blocks_before_loading_archive(self):
        with self.assertRaisesRegex(ValueError, "checksum mismatch"):
            fdr_archive_evidence(ARCHIVE, expected_sha256="0" * 64)

    @unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("numpy", "scipy")),
                         "install the FDR extra")
    def test_one_real_asof_forecast_and_independent_invariants(self):
        # The rolling production archive is allowed to change. This smoke fixture
        # is explicitly pinned; do not silently exercise another snapshot.
        import hashlib
        if hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() != PIN:
            self.skipTest("Pinned historical archive is not the checked-out rolling copy")
        result = run_archived_fdr(ROOT, ARCHIVE, expected_sha256=PIN)
        self.assertEqual(result["purpose"], "shadow_inference_not_a_backtest")
        self.assertEqual(result["history_rows"], 140)
        rows = result["predictions"]
        self.assertEqual(len(rows), 20)
        self.assertEqual({r["fixture_id"] for r in rows}, set(range(141, 151)))
        for a, b in zip(rows[::2], rows[1::2], strict=True):
            self.assertEqual(a["venue"] + b["venue"], "HA")
            self.assertEqual(a["opponent_id"], b["team_id"])
            self.assertEqual(a["gameweek"], 15)
            self.assertAlmostEqual(a["win_probability"], b["loss_probability"])
            self.assertAlmostEqual(a["projected_goals"], b["projected_goals_against"])
            for row in (a, b):
                self.assertEqual(row["status"], "research_only")
                self.assertAlmostEqual(sum(row[k] for k in
                    ("win_probability", "draw_probability", "loss_probability")), 1)
                self.assertAlmostEqual(row["expected_league_points"],
                    3 * row["win_probability"] + row["draw_probability"])
