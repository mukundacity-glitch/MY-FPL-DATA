"""Verify retained reference sources without importing or running them."""
import ast
from hashlib import sha1, sha256
import json
from pathlib import Path, PurePosixPath
import unittest

ROOT = Path(__file__).resolve().parents[2]
V1 = ROOT / "legacy_benchmarks/v1"
V2 = ROOT / "legacy_benchmarks/v2/source_inventory.json"


def blob(raw):
    return sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()


class MathSourceArchiveTests(unittest.TestCase):
    def test_all_original_reference_bytes_remain_pinned(self):
        raw = (V1 / "archive_index.json").read_bytes()
        self.assertEqual(blob(raw), "e5907a98718096bf0ca6eab05ed3b6302e46dba5")
        index = json.loads(raw)
        self.assertEqual(index["status"], "reference_only")
        files = index["files"]
        self.assertEqual(len(files), 130)
        self.assertEqual(len({r["path"] for r in files}), 130)
        self.assertEqual(len({r["git_blob"] for r in files}), 121)
        for entry in files:
            with self.subTest(path=entry["path"]):
                relative = PurePosixPath(entry["path"])
                self.assertFalse(relative.is_absolute())
                self.assertNotIn("..", relative.parts)
                path = V1.joinpath(*relative.parts)
                self.assertTrue(path.resolve().is_relative_to(V1.resolve()))
                self.assertFalse(path.is_symlink())
                data = path.read_bytes()
                self.assertEqual(len(data), entry["size"])
                self.assertEqual(blob(data), entry["git_blob"])

    def test_transformed_notebook_archive_sha256(self):
        receipt = json.loads((V1 / "notebooks/source_receipt.json").read_bytes())
        for entry in receipt["files"]:
            with self.subTest(name=entry["name"]):
                data = (ROOT / entry["destination"]).read_bytes()
                self.assertEqual(sha256(data).hexdigest(), entry["archive_sha256"])
                self.assertEqual(blob(data), entry["git_blob"])

    def test_v5_excerpt_is_pinned_and_not_a_live_adapter(self):
        doc = json.loads(V2.read_bytes())
        self.assertFalse(doc["production_release_enabled"])
        self.assertEqual(doc["scope"], "reference_only_no_execution_or_promotion")
        v5 = next(x for x in doc["models"] if x["id"] == "VORTEX calibrated xPts v5")
        self.assertEqual(v5["archive_git_blob"], "b7b1f2eb62a46018d6900cd7157759f0654bbdfa")
        data = (ROOT / "legacy_benchmarks/v2/website/portable_v5_player_math.py").read_bytes()
        self.assertEqual(blob(data), "b7b1f2eb62a46018d6900cd7157759f0654bbdfa")
        tree = ast.parse(data)
        names = {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
        self.assertEqual(names, {"_f", "xmins_estimate", "_clamp", "_rate90",
                                 "_appearance_components", "_strength_ratio",
                                 "_clean_sheet_probability", "fixture_projection", "fixture_xpts"})
        self.assertTrue(all(isinstance(node, (ast.Import, ast.ImportFrom, ast.Assign, ast.FunctionDef))
                            for node in tree.body))
        missing = next(x for x in doc["models"] if x.get("requested_version") == "V4")
        self.assertIsNone(missing["id"])
        self.assertEqual(missing["status"], "unresolved_no_authenticated_source_identity")
