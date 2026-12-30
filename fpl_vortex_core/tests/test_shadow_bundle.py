"""Exercise real Parquet encoding; nulls and empty tables retain their types."""
import hashlib
import importlib.util
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from test_invariants import SCHEMA, sample
from fpl_vortex_core.publishing import bundle


@skipUnless(importlib.util.find_spec("pyarrow"), "install the Parquet extra")
class BundleTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_roundtrip_and_typed_empty_table(self):
        import pyarrow as pa
        import pyarrow.parquet as pq

        snap = sample()
        path = bundle.export_bundle(snap, SCHEMA, self.root)
        self.assertEqual(bundle.verify_bundle(path, SCHEMA), snap)
        self.assertEqual(bundle.export_bundle(snap, SCHEMA, self.root), path)
        self.assertEqual(list(self.root.iterdir()), [path])
        player_table = pq.read_table(path / "player_fixture_forecasts.parquet")
        self.assertIsNone(player_table["points_pmf"][0].as_py())
        blank = pq.read_table(path / "actual_player_fixtures.parquet")
        self.assertEqual(len(blank), 0)
        self.assertEqual(blank.schema.field("player_id").type, pa.int64())
        self.assertFalse(json.loads((path / "manifest.json").read_bytes())["production_release_enabled"])

    def test_rehashed_divergent_parquet_is_rejected(self):
        import pyarrow as pa
        import pyarrow.parquet as pq

        path = bundle.export_bundle(sample(), SCHEMA, self.root)
        name = "player_fixture_forecasts.parquet"
        target = path / name
        old = pq.read_table(target)
        index = old.schema.get_field_index("expected_minutes")
        new = old.set_column(index, old.schema.field(index), pa.array([10., 10.]))
        pq.write_table(new, target, use_compliant_nested_type=False)
        manifest_path = path / "manifest.json"
        manifest = json.loads(manifest_path.read_bytes())
        manifest["files"][name]["sha256"] = hashlib.sha256(target.read_bytes()).hexdigest()
        manifest_path.write_bytes(bundle._canonical(manifest))
        with self.assertRaisesRegex(ValueError, "values or schema differ"):
            bundle.verify_bundle(path, SCHEMA)

    def test_bool_not_accepted_as_manifest_row_count(self):
        path = bundle.export_bundle(sample(), SCHEMA, self.root)
        manifest_path = path / "manifest.json"
        manifest = json.loads(manifest_path.read_bytes())
        manifest["files"]["sources.parquet"]["rows"] = True
        manifest_path.write_bytes(bundle._canonical(manifest))
        with self.assertRaisesRegex(ValueError, "row-count mismatch"):
            bundle.verify_bundle(path, SCHEMA)

    def test_failed_write_is_never_visible(self):
        with patch("pyarrow.parquet.write_table", side_effect=OSError("test disk failure")):
            with self.assertRaisesRegex(OSError, "test disk failure"):
                bundle.export_bundle(sample(), SCHEMA, self.root)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_concurrent_same_snapshot_is_idempotent(self):
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: bundle.export_bundle(sample(), SCHEMA, self.root), range(2)))
        self.assertEqual(results[0], results[1])
        self.assertEqual(list(self.root.iterdir()), [results[0]])

    def test_symlink_is_rejected_even_if_bytes_identical(self):
        path = bundle.export_bundle(sample(), SCHEMA, self.root)
        filename = "team_horizon_forecasts.parquet"
        target = path / filename
        outside = self.root / filename
        target.rename(outside)
        target.symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "Unsafe bundle file"):
            bundle.verify_bundle(path, SCHEMA)
