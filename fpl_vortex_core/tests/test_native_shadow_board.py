import importlib.util
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fpl_vortex_core.media.boards import SIZE, render_fixture_board
from test_fdr_archive_integration import ROOT

FONTS = [Path(f"/usr/share/fonts/truetype/dejavu/DejaVuSans{s}.ttf") for s in ("", "-Bold")]


@unittest.skipUnless(importlib.util.find_spec("PIL") and all(p.is_file() for p in FONTS),
                     "requires Pillow and DejaVu Sans")
class NativeBoardTests(unittest.TestCase):
    def test_real_png_and_no_overflow(self):
        from PIL import Image

        rows, teams = [], {}
        for fid in range(10):
            for index, venue in enumerate("HA"):
                a = fid * 2 + index
                teams[a] = (f"Team {a}" if a else "A Longer Football Club Name")
                rows.append(dict(gameweek=15, fixture_id=fid + 1, venue=venue, team_id=a,
                                 opponent_id=fid * 2 + 1 - index, status="research_only",
                                 projected_goals=1.25, cs_probability=None if index else .12))
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "board.png"
            report = {"purpose": "shadow_inference_not_a_backtest", "predictions": rows}
            bounds = render_fixture_board(ROOT, report, teams, output, regular_font=FONTS[0], bold_font=FONTS[1])
            self.assertEqual(len(bounds), 59)
            with Image.open(output) as image:
                image.load()
                self.assertEqual(image.size, SIZE)
                self.assertGreater(len(image.getcolors(100000)), 100)
            teams[0] = "Test long name " * 100
            with self.assertRaisesRegex(ValueError, "does not fit"):
                render_fixture_board(ROOT, report, teams, Path(tmp) / "bad.png",
                                     regular_font=FONTS[0], bold_font=FONTS[1])
            self.assertFalse((Path(tmp) / "bad.png").exists())
