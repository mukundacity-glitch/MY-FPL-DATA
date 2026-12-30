import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fpl_vortex_core.publishing.selected_decisions import export, read_tables

ROOT = Path(__file__).resolve().parents[2]
ROSTER = ROOT / "independent_data/archive/latest.json.gz"


class SelectedDecisionTables(unittest.TestCase):
    def setUp(self):
        if not (bundle := os.environ.get("FPL_MASTER_PHASE1_BUNDLE")):
            self.skipTest("requires authorized selected V3 edition")
        self.bundle = Path(bundle)

    def test_selected_edition_exports_reconciled_plans_and_picks(self):
        with TemporaryDirectory() as temp:
            r = export(ROOT, self.bundle, ROSTER, temp, expected_sha256=self.bundle.name)
            self.assertFalse(r["production_release_enabled"])
            self.assertEqual(r["source_edition_sha256"], self.bundle.name)
            self.assertEqual({n: t["rows"] for n,t in r["tables"].items()}, {"plans": 6, "picks": 90})
            folder = Path(temp) / r["decision_sha256"]
            d = json.loads((folder / "decisions.json").read_bytes())
            self.assertEqual(d["availability"]["transfers"], "no_authenticated_manager_state")
            self.assertEqual(sum(p["decision"] == "generic_free_hit_one_week" for p in d["plans"]), 1)
            for plan in d["plans"]:
                scope = plan["decision"], plan["gameweek"]
                picks = [p for p in d["picks"] if (p["decision"], p["gameweek"]) == scope]
                self.assertEqual(sum(p["starts"] for p in picks), 11)
                self.assertEqual(sorted(p["bench_order"] for p in picks if not p["starts"]), [1,2,3,4])
                xi = {p["player_id"]: p["projected_xpts"] for p in picks if p["starts"]}
                self.assertIn(plan["vice_id"], xi)
                self.assertAlmostEqual(sum(xi.values()) + xi[plan["captain_id"]], plan["captain_adjusted_xpts"])

    def test_consumer_rejects_corrupted_parquet_and_wrong_selected_edition(self):
        with TemporaryDirectory() as temp:
            r = export(ROOT, self.bundle, ROSTER, temp, expected_sha256=self.bundle.name)
            uid = r["decision_sha256"]
            folder = Path(temp) / uid
            with self.assertRaisesRegex(ValueError, "Wrong decision edition"):
                read_tables(folder, expected_decision_sha256=uid, expected_source_sha256="0"*64)
            filename = folder / "plans.parquet"
            filename.write_bytes(filename.read_bytes() + b"corrupt")
            with self.assertRaisesRegex(ValueError, "Parquet digest"):
                read_tables(folder, expected_decision_sha256=uid, expected_source_sha256=self.bundle.name)

    def test_wrong_roster_and_unverified_horizon_stop_export(self):
        for roster, horizon, message in (("wrong",5,"Roster does not match"), ("correct",6,"Only one to five")):
            with self.subTest(roster=roster,horizon=horizon), TemporaryDirectory() as d:
                supplied = Path(d) / "foreign.gz" if roster == "wrong" else ROSTER
                if roster == "wrong":
                    supplied.write_bytes(b"foreign archive")
                out = Path(d) / "out"
                with self.assertRaisesRegex(ValueError, message):
                    export(ROOT, self.bundle, supplied, out, expected_sha256=self.bundle.name, horizon=horizon)
                self.assertFalse(out.exists())
