import os
from pathlib import Path
import tempfile
import unittest

from PIL import Image, ImageCms

import preflight as p


class Contract(unittest.TestCase):
    def test_palette_pairs_and_exceptions(self):
        self.assertEqual((p.T["slide"]["width"], p.T["slide"]["height"]), (3840,2160))
        self.assertEqual(p.T["fdr"]["4"], ["#FF005A","#FFFFFF"])
        for tier, pair in p.T["fdr"].items():
            ratio = p.contrast(*map(p.rgb,pair))
            self.assertGreaterEqual(ratio, 3 if tier in ("1","4") else 7)
        self.assertLess(p.contrast(p.rgb("#EF4444"),p.rgb("#FFFFFF")), 7)
        self.assertEqual(p.T["heat"]["xpts_per_gw"][1], [2,"orange"])

    def test_font_integrity_and_self_contained_css(self):
        css = p.embedded_style("slide")
        self.assertEqual(css.count("@font-face{"),7)
        self.assertEqual(css.count("data:font/ttf;base64,"),7)
        self.assertNotIn("https://",css)

    def test_missing_assets_are_named_in_final(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            players = [{"asset_name":"EXAMPLE","club":"ABC","hero":True}]
            errors = p.asset_inventory(path,players,[],"final")
            self.assertIn("EXAMPLE_ABC.png",errors[0])
            self.assertIn("ABC.png or ABC.svg",errors[1])
            self.assertEqual(p.asset_inventory(path,players,[],"sample"),[])
            with self.assertRaisesRegex(ValueError,"unlisted owner asset"):
                p.embed_assets("{{ASSET:OTHER.png}}",path,{"players":players,"clubs":[]},"sample")

    def test_proof_and_negative_browser_cases(self):
        browser = os.environ.get("VORTEX_CHROMIUM")
        if not browser:
            self.skipTest("Set VORTEX_CHROMIUM to the installed browser")
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            source = (p.ROOT/"test_plate.html").read_text().replace("<!-- VORTEX_STYLE -->",p.embedded_style("slide"))
            metrics = p.inspect(source,tmp/"proof.png",tmp/"phone.png",executable=browser)
            self.assertGreaterEqual(len(metrics["text"]),20)
            with Image.open(tmp/"proof.png") as proof:
                self.assertEqual(proof.size, (3840,2160))
                icc = ImageCms.ImageCmsProfile(__import__('io').BytesIO(proof.info["icc_profile"]))
                self.assertIn("sRGB",ImageCms.getProfileName(icc))
            with Image.open(tmp/"phone.png") as phone:
                self.assertEqual(phone.size, (640,360))
            with self.assertRaisesRegex(ValueError,"typography floor"):
                p.inspect(source.replace("class=\"vx-subtitle","style=\"font-size:32px\" class=\"vx-subtitle",1),tmp/"bad.png",executable=browser)
            with self.assertRaisesRegex(ValueError,"contrast"):
                p.inspect(source.replace("class=\"vx-subtitle","style=\"color:#162348\" class=\"vx-subtitle",1),tmp/"bad.png",executable=browser)
            with self.assertRaisesRegex(ValueError,"outside safe"):
                p.inspect(source.replace("class=\"vx-subtitle","style=\"top:0\" class=\"vx-subtitle",1),tmp/"bad.png",executable=browser)
            self.assertFalse((tmp/"bad.png").exists())

    def test_thumbnail(self):
        browser = os.environ.get("VORTEX_CHROMIUM")
        if not browser:
            self.skipTest("Set VORTEX_CHROMIUM to the installed browser")
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            source = ('<!doctype html><meta charset="utf-8">' + p.embedded_style("thumbnail") +
                '<main class="vx-canvas" data-vx-bg="#0B1B3A">'
                '<h1 class="vx-thumbnail-title" data-vx-type="thumbnail_title" data-vx-box="title" '
                'style="position:absolute;left:90px;top:200px">TYPE QA CHECK</h1></main>')
            p.inspect(source,tmp/"proof.jpg",tmp/"phone.png","thumbnail",browser)
            with Image.open(tmp/"proof.jpg") as proof:
                self.assertEqual((proof.format,proof.size), ("JPEG",(1280,720)))
            self.assertLess((tmp/"proof.jpg").stat().st_size,2000000)
            with Image.open(tmp/"phone.png") as phone:
                self.assertEqual(phone.size, (320,180))

if __name__ == "__main__":
    unittest.main()
