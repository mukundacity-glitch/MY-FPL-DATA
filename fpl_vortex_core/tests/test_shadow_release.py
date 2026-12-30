from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fpl_vortex_core.ingestion.point_in_time import instant
from fpl_vortex_core.master import export
from fpl_vortex_core.publishing import shadow_release as shadow

ROOT = Path(__file__).resolve().parents[2]
PINS = ROOT / "historical_evidence/phase1_validation/master_v3_source_pins.json"
ROSTER = ROOT / "independent_data/archive/latest.json.gz"


class ShadowReleaseTests(unittest.TestCase):
    def test_invalid_identity_never_redirects_reader_outside_root(self):
        with TemporaryDirectory() as d:
            opts = dict(as_of="2026-12-08T09:00:00Z", season="2026-27", gameweek=15,
                        contract_sha256="a" * 64, expected_pointer_sha256=None)
            with self.assertRaisesRegex(ValueError, "lowercase SHA-256"):
                shadow.select(d, digest="../another-file", **opts)
            self.assertFalse((Path(d) / shadow.POINTER).exists())

    def test_real_master_shadow_lifecycle(self):
        source = os.environ.get("FPL_DAY1_V3_SOURCE_DIR")
        if not source:
            self.skipTest("requires the authorized Master source archive")
        pins = json.loads(PINS.read_bytes())
        with TemporaryDirectory() as d:
            root = Path(d)
            first = export(ROOT, source, pins, ROSTER, root, budget_tenths=1000)
            second = export(ROOT, source, pins, ROSTER, root, budget_tenths=1049)
            self.assertNotEqual(first, second)
            meta = json.loads((second / "receipt.json").read_text())
            clock = instant(meta["original_forecast_frozen_at"]) + timedelta(minutes=1)
            opts = dict(as_of=clock.isoformat(), season=meta["season"], gameweek=meta["gameweek"],
                        contract_sha256=meta["shared_contract_sha256"])

            def change(digest, token):
                return shadow.select(root, digest=digest, expected_pointer_sha256=token, **opts)

            self.assertRaises(FileNotFoundError, shadow.resolve, root, **opts)
            p1, token1 = change(first.name, None)
            self.assertEqual((p1["current"], p1["previous"], p1["revision"]), (first.name, None, 1))
            self.assertEqual(change(first.name, token1), (p1, token1))
            with patch.object(shadow.os, "replace", side_effect=OSError("interrupted before replace")):
                with self.assertRaisesRegex(OSError, "interrupted"):
                    change(second.name, token1)
            self.assertEqual(shadow.resolve(root, **opts)[:2], (p1, token1))
            self.assertEqual(list(root.glob(".shadow-pointer-*")), [])

            def writer():
                try:
                    return change(second.name, token1)
                except ValueError as e:
                    return str(e)
            with ThreadPoolExecutor(2) as executor:
                outcomes = list(executor.map(lambda _: writer(), range(2)))
            self.assertEqual(outcomes.count("Shadow pointer changed; reread before updating"), 1)
            p2, token2, selected = shadow.resolve(root, **opts)
            self.assertEqual((p2["current"], p2["previous"], p2["revision"]), (second.name, first.name, 2))
            self.assertEqual(len(selected["tables"]["player_fixture"]), 3395)

            with self.assertRaisesRegex(ValueError, "stale"):
                shadow.select(root, rollback=True, expected_pointer_sha256=token2,
                              **{**opts, "as_of": (clock + timedelta(hours=12)).isoformat()})
            for field, value in (("gameweek", 16), ("season", "2025-26"), ("contract_sha256", "b"*64)):
                with self.assertRaisesRegex(ValueError, "Wrong shadow"):
                    shadow.resolve(root, **{**opts, field: value})
            path = second / "team_fixture.parquet"
            path.write_bytes(path.read_bytes() + b"damaged")
            with self.assertRaisesRegex(ValueError, "Parquet receipt mismatch"):
                shadow.resolve(root, **opts)
            p3, token3 = shadow.select(root, rollback=True, expected_pointer_sha256=token2, **opts)
            self.assertEqual((p3["current"], p3["previous"], p3["revision"]), (first.name, second.name, 3))
            self.assertEqual(shadow.resolve(root, **opts)[:2], (p3, token3))
            self.assertTrue(second.is_dir())
