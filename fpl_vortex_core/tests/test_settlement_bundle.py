from hashlib import sha256
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fpl_vortex_core.publishing.settlement_bundle import normalize, export_settlement, verify_settlement

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / "fpl_vortex_core/tests/fixtures/independent_archive_4a18831.json.gz"
SHA = "4a18831a1d109ef92b549223c6ef0f06776fa1d0d45b56460041104096d4b707"


class SettlementTests(unittest.TestCase):
    def test_actual_archive_is_normalized_without_feature_leakage(self):
        doc = normalize(ARCHIVE, expected_sha256=SHA)
        tables = doc["tables"]
        self.assertEqual(len(tables["settled_fixtures"]), 140)
        self.assertEqual(len(tables["player_fixture_outcomes"]), 9267)
        self.assertEqual(doc["provenance"]["usage"], "retrospective_outcomes_only")
        self.assertNotIn("ownership", tables["player_dimensions"][0])
        player = next(row for row in tables["player_gameweek_outcomes"]
                      if row["player_id"] == row["gameweek"] == 1)
        self.assertEqual((player["points"], player["minutes"], player["expected_goals"]), (6, 90, 0.0))

    def test_canonical_parquet_and_corruption_check(self):
        try:
            import pyarrow  # noqa: F401
        except ImportError:
            self.skipTest("requires the Parquet extra")
        with TemporaryDirectory() as output:
            p = export_settlement(ARCHIVE, output, expected_sha256=SHA)
            self.assertEqual(p, export_settlement(ARCHIVE, output, expected_sha256=SHA))
            locked = p / "settled_fixtures.json"
            locked.write_bytes(locked.read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                verify_settlement(p, expected_source_sha256=SHA)

    def test_wrong_digest_and_gameweek_join_fail(self):
        with self.assertRaisesRegex(ValueError, "checksum mismatch"):
            normalize(ARCHIVE, expected_sha256="0" * 64)
        doc = json.loads(gzip.decompress(ARCHIVE.read_bytes()))
        fixture_outside_gw1 = next(r["id"] for r in doc["fixtures"] if r["event"] == 2)
        doc["live"]["1"]["elements"][0]["explain"][0]["fixture"] = fixture_outside_gw1
        data = gzip.compress(json.dumps(doc).encode(), mtime=0)
        with TemporaryDirectory() as output:
            archive = Path(output) / "audit-input.gz"
            archive.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "different gameweek"):
                normalize(archive, expected_sha256=sha256(data).hexdigest())
