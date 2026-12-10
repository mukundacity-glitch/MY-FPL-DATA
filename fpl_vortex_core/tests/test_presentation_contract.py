from pathlib import Path
import unittest
from fpl_vortex_core.contracts.presentation import assemble

ROOT=Path(__file__).resolve().parents[2]


class PresentationContractTests(unittest.TestCase):
    def test_package_preserves_current_separate_runtimes(self):
        values=assemble(ROOT)
        self.assertFalse(values["audio_generated"])
        self.assertFalse(values["publishing_enabled"])
        self.assertEqual(values["narration"]["voice"],"en-GB-RyanNeural")
        self.assertEqual(values["narration"]["profiles"]["default"],dict(rate="+7%",pitch="+0Hz",volume="+0%"))
        self.assertEqual(values["narration"]["profiles"]["animated"],dict(rate="+16%",pitch="+4Hz",volume="+0%"))
        self.assertEqual(values["video_4k_px"],dict(title=100,section=72,card_header=54,table_cell=44,caption=36))
        self.assertEqual([r["bg"] for r in values["fdr_tiers"]],["#4BC850","#66D8E8","#E7E7E7","#A92C65","#5F1F44"])
        self.assertTrue(values["font_families"]["display"].startswith("Arial, "))
        self.assertEqual(values["settings_sha256"],assemble(ROOT)["settings_sha256"])
