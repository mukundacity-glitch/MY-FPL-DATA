from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fpl_vortex_core.publishing.decision_shadow import export_decision

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT/"fpl_vortex_core/tests/fixtures/independent_archive_4a18831.json.gz"
PIN = "4a18831a1d109ef92b549223c6ef0f06776fa1d0d45b56460041104096d4b707"


class DecisionShadowTests(unittest.TestCase):
    def test_real_pinned_draft_uses_original_lineup_but_does_not_invent_a_chip_plan(self):
        try:
            import pyarrow  # noqa
        except ImportError:
            self.skipTest("requires Parquet extra")
        with TemporaryDirectory() as d:
            p = export_decision(ROOT, ARCHIVE, d, expected_sha256=PIN)
            doc = json.loads((p/"decision.json").read_bytes())
            self.assertFalse(doc["metadata"]["production_release_enabled"])
            self.assertIsNone(doc["metadata"]["chip_recommendation"])
            self.assertIsNone(doc["metadata"]["transfer_plan"])
            self.assertEqual(Counter(row["position"] for row in doc["squad"]), dict(GK=2,DEF=5,MID=5,FWD=3))
            self.assertEqual(sum(r["starts"] for r in doc["squad"]), 11)
            self.assertAlmostEqual(sum(r["xpts"] for r in doc["squad"] if r["starts"])+
                                   next(r["xpts"] for r in doc["squad"] if r["captain"]), 59.68)
            self.assertEqual(doc["metadata"]["captain"], 115)
