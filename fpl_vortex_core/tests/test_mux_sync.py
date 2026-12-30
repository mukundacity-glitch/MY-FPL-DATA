import unittest
import numpy as np
from fpl_vortex_core.media.mux_sync import compare

class MuxSyncTest(unittest.TestCase):
    def setUp(self):
        self.x = np.random.default_rng(37).normal(0, .1, 96000)

    def test_aligned(self):
        self.assertTrue(compare(self.x, self.x*.5)["aligned"])

    def test_delay(self):
        self.assertFalse(compare(self.x, np.r_[np.zeros(800),self.x])["aligned"])

    def test_unrelated(self):
        self.assertFalse(compare(self.x, self.x[::-1])["aligned"])

    def test_silent_reference(self):
        with self.assertRaises(ValueError):
            compare(self.x*0, self.x)

    def test_scene_coverage_and_a_late_scene(self):
        times = [0, 1, 2, 3, 4, 5, 6]
        self.assertEqual(len(compare(self.x, self.x, scene_boundaries=times)["windows"]), 6)
        late = self.x.copy()
        late[48000:64000] = np.r_[np.zeros(800), self.x[48000:63200]]
        report = compare(self.x, late, scene_boundaries=times)
        self.assertFalse(report["aligned"])
        self.assertAlmostEqual(report["windows"][3]["lag_ms"], 50)
        with self.assertRaisesRegex(ValueError, "complete|cover"):
            compare(self.x, self.x, scene_boundaries=[0, 2, 5])
