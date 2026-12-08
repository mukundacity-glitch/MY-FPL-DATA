import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

from fpl_vortex_core.adapters.fdr_blend import mix_scores
from fpl_vortex_core.adapters.fdr_planner import HORIZONS, _rollup, plan
from fpl_vortex_core.contracts.shared_bundle import shared_manifest, verify_shared_manifest
from test_fdr_archive_integration import ROOT, ARCHIVE, PIN


class SharedContractTests(unittest.TestCase):
    def test_rules_and_design_are_bound_to_the_same_contract(self):
        actual = shared_manifest(ROOT)
        self.assertFalse(actual["production_release_enabled"])
        self.assertTrue({"design_tokens","season_rules","forecast_schema","model_registry"} <= actual["components"].keys())
        self.assertRegex(verify_shared_manifest(ROOT, actual), "^[a-f0-9]{64}$")
        actual["components"]["season_rules"]["sha256"] = "a"*64
        with self.assertRaisesRegex(ValueError, "Different math"):
            verify_shared_manifest(ROOT, actual)

    def test_css_and_site_tokens_regenerate_exactly_from_canonical_json(self):
        import subprocess, sys, shutil
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            for name in ("generate.py", "design_tokens.json"):
                shutil.copyfile(ROOT / "design_system" / name, path / name)
            subprocess.run([sys.executable, str(path / "generate.py")], check=True, timeout=15)
            for renderer_export in ("theme.css", "tailwind.tokens.ts"):
                self.assertEqual((path / renderer_export).read_bytes(),
                                 (ROOT / "design_system" / renderer_export).read_bytes())

    def test_double_pending_and_late_season_kept_distinct(self):
        base = dict(attack_fdr=2, defence_fdr=4, overall_fdr=3,
                    projected_goals=1.7, cs_probability=.3)
        picks = [dict(base, fixture_id=123, gameweek=37), dict(base, fixture_id=124, gameweek=37)]
        row = _rollup(1, 37, 6, picks, [{"gameweek":38}], [])
        self.assertEqual(row["end_gameweek"], 38)
        self.assertTrue(row["season_truncated"])
        self.assertEqual([c["status"] for c in row["coverage"]], ["scheduled","pending"])
        self.assertAlmostEqual(row["known_fixtures_expected_clean_sheets"], .6)
        self.assertIsNone(_rollup(1, 32, 1, [], [], [66])["mean_overall_fdr"])

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "requires NumPy")
    def test_shrinkage_keeps_score_mass_with_unequal_grids(self):
        import numpy as np
        smaller = np.array([[.25,0],[0,.75]])
        larger = np.zeros((3,3))
        larger[2,2] = 1
        mixed = mix_scores(smaller, larger, .5)
        self.assertAlmostEqual(float(mixed.sum()), 1)
        self.assertEqual(mixed[0,0], .125)
        self.assertEqual(mixed[2,2], .5)

    @unittest.skipUnless(all(importlib.util.find_spec(k) for k in ("numpy","scipy")),
                         "requires FDR math extras")
    def test_real_schedule_full_rollups_and_stale_refusal(self):
        if hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() != PIN:
            self.skipTest("Pinned historical archive unavailable")
        fresh = plan(ROOT, ARCHIVE, expected_sha256=PIN, now="2026-12-08T09:00:00Z")
        self.assertEqual(fresh["mode"], "fresh_shadow")
        self.assertEqual(fresh["start_gameweek"], 15)
        self.assertEqual({h["requested_horizon"] for h in fresh["horizons"]}, set(HORIZONS))
        self.assertEqual(len(fresh["horizons"]), 100)
        self.assertEqual(len(fresh["predictions"]), 160)
        self.assertEqual(fresh["shared_contract_sha256"], shared_manifest(ROOT)["contract_sha256"])
        with self.assertRaisesRegex(ValueError, "No fresh"):
            plan(ROOT, ARCHIVE, expected_sha256=PIN, now="2026-12-08T23:00:00Z")
        data = json.loads(gzip.decompress(ARCHIVE.read_bytes()))
        first = next(row for row in data["fixtures"] if row["event"] == 15)
        first["kickoff_time"] = None
        raw = gzip.compress(json.dumps(data).encode())
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "pending.json.gz"
            file.write_bytes(raw)
            changed = plan(ROOT,file,expected_sha256=hashlib.sha256(raw).hexdigest(),
                           now="2026-12-08T09:00:00Z")
        self.assertEqual(len(changed["predictions"]), 158)
        rows = [r for r in changed["horizons"] if r["team_id"] in (first["team_h"], first["team_a"]) and r["requested_horizon"]==1]
        self.assertEqual({r["coverage"][0]["status"] for r in rows}, {"pending"})
        self.assertTrue(all(r["mean_overall_fdr"] is None for r in rows))

    def test_cannot_skip_open_round_or_use_invalid_season(self):
        from fpl_vortex_core.adapters.fdr_archive import fdr_archive_evidence
        if hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() != PIN:
            self.skipTest("Pinned historical archive unavailable")
        for mode, message in (("two_next","exactly one"),("skipped","earlier open"),("season","archive season")):
            data = json.loads(gzip.decompress(ARCHIVE.read_bytes()))
            if mode == "two_next":
                data["bootstrap"]["events"][15]["is_next"] = True
            elif mode == "skipped":
                data["bootstrap"]["events"][14]["is_next"] = False
                data["bootstrap"]["events"][15]["is_next"] = True
                data["next_gameweek"] = 16
            else:
                data["period"]["season"] = "2026-99"
            raw = gzip.compress(json.dumps(data).encode())
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                file = Path(tmp) / "changed.json.gz"
                file.write_bytes(raw)
                with self.assertRaisesRegex(ValueError, message):
                    fdr_archive_evidence(file, expected_sha256=hashlib.sha256(raw).hexdigest())
