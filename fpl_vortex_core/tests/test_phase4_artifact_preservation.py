"""Keep the original pre-deadline research artifact intact for later scoring."""
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import unittest
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[2] / "historical_evidence/phase4_2026_27"


class Phase4ArtifactPreservationTests(unittest.TestCase):
    def test_prospective_pair_is_the_authenticated_predeadline_artifact(self):
        path = ROOT / "phase4-prospective-pair.zip"
        self.assertEqual(sha256(path.read_bytes()).hexdigest(),
                         "be67517e703370638ca234452c76c0234514556c0cd4ec76772b999a2a2d714e")
        with ZipFile(path) as archive:
            self.assertEqual(archive.namelist(), ["phase4-paired.json"])
            raw = archive.read("phase4-paired.json")
        self.assertEqual(sha256(raw).hexdigest(),
                         "cd48f338a3c8c931db42990a861d4d505adfc1005fd8f763b1c65f281a952111")
        document = json.loads(raw)
        meta = document["metadata"]
        self.assertEqual(meta["engine_commit"], "ce3d873c0f254da38a0b8c8d57ed1e8ec293749b")
        self.assertLess(datetime.fromisoformat(meta["information_cutoff"]),
                        datetime.fromisoformat(meta["deadline"].replace("Z", "+00:00")))
        self.assertEqual((meta["origin_gameweek"], meta["through_gameweek"]), (16, 25))
        self.assertFalse(meta["promotion_allowed"])
        self.assertFalse(meta["production_release_enabled"])
        self.assertEqual(len(document["player_fixture"]), 6830)
        self.assertEqual(len(document["player_gameweek"]), 6830)

    def test_historical_replay_is_the_original_artifact(self):
        path = ROOT / "phase4-historical-replay.zip"
        self.assertEqual(sha256(path.read_bytes()).hexdigest(),
                         "8ff32028838b274b1213c9648519be927f4c0cde9741895df374cdae2b258a92")
        with ZipFile(path) as archive:
            self.assertEqual(archive.namelist(), ["phase4-history.json"])
            self.assertEqual(sha256(archive.read("phase4-history.json")).hexdigest(),
                             "eaf2b29897f717d3836ab07c92a0f9bb640e9a3d228ab3eb6dfa594c8121e2c8")


if __name__ == "__main__":
    unittest.main()
