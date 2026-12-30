import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fpl_vortex_core.publishing.day1_v3_archive import _stats, _close, export, read_bundle

ROOT = Path(__file__).resolve().parents[2]
PINS = json.loads((ROOT/"historical_evidence/phase1_validation/day1_v3_source_pins.json").read_bytes())
SCHEDULE = ROOT/"historical_evidence/continuous_shadow/fdr/sources"/(PINS["official_schedule"] + ".json.gz")


class Day1V3ArchiveTests(unittest.TestCase):
    def test_bad_quantiles_and_inconsistent_means_are_rejected(self):
        r = dict(expected_minutes=70, expected_goals=.15, expected_assists=.2, return_mc_mean=5,
                 return_mc_std=2, return_p10=1, return_p25=2, return_p50=5,
                 return_p75=6, return_p90=8, prob_10_plus=.03, prob_15_plus=.001)
        self.assertEqual(_stats(r)["return_mc_mean"],5)
        with self.assertRaisesRegex(ValueError,"ordering or range"):
            _stats({**r,"return_p10":7})
        with self.assertRaisesRegex(ValueError,"ordering or range"):
            _stats({**r,"prob_15_plus":.1})
        with self.assertRaisesRegex(ValueError,"did not reconcile"):
            _close(1.1,2.5)

    def test_authentic_original_data_and_consumer_read_back(self):
        if not (source := os.environ.get("FPL_DAY1_V3_SOURCE_DIR")):
            self.skipTest("set FPL_DAY1_V3_SOURCE_DIR to the authorized original archive")
        with TemporaryDirectory() as d:
            path = export(source,PINS,SCHEDULE,d)
            artifact = read_bundle(path, expected_sha256=path.name)
            self.assertFalse(artifact["metadata"]["production_release_enabled"])
            self.assertEqual({k:len(v) for k,v in artifact["tables"].items()},
                             dict(player_fixture=3395,player_gameweek=679,player_horizon=1358))
            self.assertTrue(all(r["return_p50"] is None for r in artifact["tables"]["player_horizon"]))
            data = path/"player_horizon.json"
            data.write_bytes(data.read_bytes()+b" ")
            with self.assertRaisesRegex(ValueError,"checksum mismatch"):
                read_bundle(path,expected_sha256=path.name)
