import hashlib
from pathlib import Path
import struct
import unittest
from tempfile import TemporaryDirectory
import wave

from fpl_vortex_core.media.pcm_alignment import align_pcm


class PcmAlignmentTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name) / "before.wav"
        self.result = Path(tmp.name) / "after.wav"
        self.signal = struct.pack("<hh", 2000, -2000) * 100
        with wave.open(str(self.source), "wb") as writer:
            writer.setparams((2, 2, 48000, 0, "NONE", "not compressed"))
            writer.writeframes(self.signal + b"\x00" * 400 + self.signal)
        self.cues = (dict(text="one", start_frame=0, end_frame=100),
                     dict(text="two", start_frame=200, end_frame=300))

    def test_real_wav_edit_preserves_signal_and_timing(self):
        result = align_pcm(self.source, self.result, self.cues, cuts=[(100, 200)])
        self.assertEqual(result["frames"], 200)
        self.assertEqual(result["cues"][1], dict(text="two", start_frame=100, end_frame=200))
        self.assertEqual(result["output_sha256"], hashlib.sha256(self.result.read_bytes()).hexdigest())
        with wave.open(str(self.result), "rb") as reader:
            self.assertEqual(reader.getnframes(), 200)
            self.assertEqual(reader.readframes(200), self.signal * 2)

    def test_cue_and_signal_cannot_be_cut(self):
        with self.assertRaisesRegex(ValueError, "intersects"):
            align_pcm(self.source, self.result, self.cues, cuts=[(99, 101)])
        with self.assertRaisesRegex(ValueError, "non-silent"):
            align_pcm(self.source, self.result, self.cues[1:], cuts=[(99, 101)])
        self.assertFalse(self.result.exists())
