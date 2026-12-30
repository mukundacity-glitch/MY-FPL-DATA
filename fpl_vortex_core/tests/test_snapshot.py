import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fpl_vortex_core.publishing import snapshot as publisher


class PublisherTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.snapshot = dict(snapshot_id="a" * 64, model_version="test-v1", season="2026-27",
                             gameweek=15, data_cutoff_timestamp="2026-12-08T10:00:00Z",
                             generated_at="2026-12-08T10:15:00Z", sources=[],
                             team_fixture_forecasts=[], player_fixture_forecasts=[],
                             player_gameweek_forecasts=[])
        self.schema = {"type": "object", "required": list(self.snapshot)}

    def export(self):
        return publisher.export_shadow(self.snapshot, self.schema, self.root)

    def test_valid_atomic_export_and_idempotence(self):
        folder = self.export()
        self.assertEqual(publisher.verify_shadow(folder), self.snapshot)
        self.assertEqual(self.export(), folder)
        self.assertEqual(list(self.root.iterdir()), [folder])
        manifest = json.loads((folder / "manifest.json").read_bytes())
        self.assertFalse(manifest["production_release_enabled"])
        self.assertEqual(manifest["mode"], "shadow_only")

    def test_write_failure_does_not_expose_snapshot(self):
        original = publisher._write
        def fail_on_manifest(path, raw):
            if path.name == "manifest.json":
                raise OSError("simulated disk failure")
            original(path, raw)
        with patch.object(publisher, "_write", side_effect=fail_on_manifest):
            with self.assertRaises(OSError):
                self.export()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_corrupted_existing_file_is_not_replaced(self):
        folder = self.export()
        path = folder / "master_forecast.json"
        path.write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "checksum mismatch"):
            self.export()
        self.assertEqual(path.read_bytes(), b"{}")

    def test_bad_manifest_rejected(self):
        folder = self.export()
        (folder / "manifest.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "manifest mismatch"):
            publisher.verify_shadow(folder)

    def test_partial_directory_rejected(self):
        folder = self.export()
        (folder / "sha256.txt").unlink()
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            publisher.verify_shadow(folder)

    def test_future_source_rejected_before_writing(self):
        self.snapshot["sources"] = [{"observed_at": "2026-12-09T00:00:00Z",
                                     "effective_at": "2026-12-08T00:00:00Z"}]
        with self.assertRaisesRegex(ValueError, "Future source"):
            self.export()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_nonfinite_export_rejected(self):
        self.snapshot["bad"] = float("nan")
        with self.assertRaises(ValueError):
            self.export()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_symlink_rejected(self):
        folder = self.export()
        path = folder / "manifest.json"
        raw = path.read_bytes()
        path.unlink()
        external = self.root / "external"
        external.write_bytes(raw)
        path.symlink_to(external)
        with self.assertRaisesRegex(ValueError, "Unsafe"):
            publisher.verify_shadow(folder)


if __name__ == "__main__":
    unittest.main()
