from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from fpl_vortex_core.publishing.wildcard_decision_export import export, build, SOURCE

ROOT=Path(__file__).resolve().parents[2]

class Export(unittest.TestCase):
    def test_real_scope_and_counts(self):
        d=build(ROOT)
        self.assertFalse(d["production_release_enabled"])
        self.assertIsNone(d["chip_recommendation"])
        self.assertEqual(len(d["weekly_plans"]),6)
        self.assertEqual(sum(row["starts"] for row in d["player_decisions"]),66)
        self.assertEqual(sum(row["captain"] for row in d["player_decisions"]),6)

    def test_atomic_concurrent_and_corruption(self):
        import pyarrow.parquet as pq
        with TemporaryDirectory() as t:
            with ThreadPoolExecutor(max_workers=2) as pool:
                a,b=list(pool.map(lambda _:export(ROOT,t),range(2)))
            self.assertEqual(a,b)
            doc=json.loads((a/"decision.json").read_bytes())
            self.assertEqual(pq.read_table(a/"player_decisions.parquet").to_pylist(),doc["player_decisions"])
            (a/"weekly_plans.parquet").write_bytes(b"corrupt")
            with self.assertRaisesRegex(ValueError,"Conflicting immutable"):
                export(ROOT,t)

    def test_altered_source_not_exported(self):
        with TemporaryDirectory() as t:
            p=Path(t)/SOURCE;p.parent.mkdir(parents=True);p.write_bytes(b"{}")
            with self.assertRaises(ValueError):build(t)
