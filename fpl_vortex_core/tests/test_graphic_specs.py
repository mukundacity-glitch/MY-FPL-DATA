import json
from pathlib import Path
import tempfile
import unittest
from fpl_vortex_core.contracts.graphic_specs import resolve_template

ROOT = Path(__file__).resolve().parents[2] / "design_system"
NAMES = "player_card player_comparison fdr_table squad_formation transfer_animation statistical_chart planning_board".split()


class GraphicSpecsTests(unittest.TestCase):
    def test_layout(self):
        for name in NAMES:
            layout = resolve_template(ROOT, name)
            assert layout["slots"]["title"]["font_px"] == 100
            assert layout["slots"]["source_and_as_of"]["font_px"] == 36
            assert layout["typography"]["video_4k_px"] == dict(title=100,section=72,card_header=54,table_cell=44,caption=36)
            for slot in layout["slots"].values():
                l,t,r,b = slot["bounds"]
                assert 132 <= l < r <= 3708 and 87 <= t < b <= 2073


    def test_fdr_palette(self):
        resolved = resolve_template(ROOT,"fdr_table")
        assert [entry["bg"] for entry in resolved["fdr"]] == [
            "#4BC850","#66D8E8","#E7E7E7","#A92C65","#5F1F44"]
        assert [resolved["palette"][key] for key in ("brand_gold","brand_green","brand_cyan","canvas")] == [
            "#CDA228","#84D21C","#14BFD1","#080F1C"]


    def test_reject_overlap(self):
        with tempfile.TemporaryDirectory() as temp:
            tmp_path=Path(temp)

            spec=json.loads((ROOT/"graphic_specs.json").read_text())
            spec["templates"]["fdr_table"]["slots"][1]["grid"]=[0,0,1,1]
            (tmp_path/"graphic_specs.json").write_text(json.dumps(spec))
            (tmp_path/"design_tokens.json").write_bytes((ROOT/"design_tokens.json").read_bytes())
            with self.assertRaisesRegex(ValueError, "Overlapping"):
                resolve_template(tmp_path,"fdr_table")
