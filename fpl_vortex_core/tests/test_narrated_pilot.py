from unittest import TestCase
from fpl_vortex_core.media.narrated_pilot import captions


class CaptionTests(TestCase):
    def test_two_phrases_and_exact_word_coverage(self):
        raw = [dict(text="Hello", offset_ticks=1000000, duration_ticks=1000000),
               dict(text="again", offset_ticks=2000000, duration_ticks=1000000),
               dict(text="Goodbye", offset_ticks=5000000, duration_ticks=1000000)]
        self.assertEqual(captions("Hello again. Goodbye.", raw, 48000), [
            dict(text="Hello again.", start_ticks=1000000, end_ticks=3000000),
            dict(text="Goodbye.", start_ticks=5000000, end_ticks=6000000)])
        with self.assertRaisesRegex(ValueError, "words do not cover"):
            captions("Hello goodbye.", raw, 48000)
        with self.assertRaisesRegex(ValueError, "beyond decoded"):
            captions("Hello again. Goodbye.", raw, 20000)

    def test_native_render_decode_with_generated_test_tone(self):
        import importlib.util
        from pathlib import Path
        import shutil
        import subprocess
        from tempfile import TemporaryDirectory

        if not importlib.util.find_spec("PIL") or not all(shutil.which(s) for s in ("ffmpeg", "ffprobe")):
            self.skipTest("Pillow and FFmpeg required")
        from PIL import Image
        from fpl_vortex_core.media.narrated_pilot import build_shadow_pilot
        with TemporaryDirectory() as temp:
            p = Path(temp)
            board, mp3 = p / "test.png", p / "tone.mp3"
            Image.new("RGB", (3840,2160), "navy").save(board)
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi",
                            "-i", "sine=frequency=440:sample_rate=48000:duration=0.6", str(mp3)],
                           check=True, timeout=30)
            timing = {"timings": [dict(text="Test", offset_ticks=1000000, duration_ticks=2000000)]}
            result = build_shadow_pilot(board, mp3, timing, "Test.", p/"out")
            self.assertEqual(result["native_pixels"], [3840,2160])
            self.assertEqual(result["fps"], 40)
            self.assertLess(result["true_peak_dbtp"], 0)
            self.assertEqual(result["cue_count"], 1)
            self.assertFalse(result["production_release_enabled"])
