import json, tempfile, unittest
from pathlib import Path
from PIL import Image
from day3_fixture import fixture_check, render_graphic, render_publishable, valid_template
from unittest.mock import patch

class Day3FixtureTests(unittest.TestCase):
    def setUp(self):
        self.data=json.loads((Path(__file__).resolve().parents[1]/'data/seed/day3_official_gw13.json').read_text())
        self.card=fixture_check(self.data['teams'],self.data['fixtures'],13)
    def test_rank(self):
        self.assertEqual([r[1] for r in self.card['rows']],['Chelsea','Coventry City','Ipswich Town','Liverpool','Nottingham Forest'])
        self.assertEqual([r[3] for r in self.card['rows']],[2.0]*5)
    def test_missing_fdr(self):
        fixtures=[dict(self.data['fixtures'][0])]; fixtures[0].pop('team_h_difficulty')
        with self.assertRaises(ValueError): fixture_check(self.data['teams'],fixtures,13)
    def test_dimensions_and_asset_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            bg=Path(tmp)/'test.png'; out=Path(tmp)/'out.png'; Image.new('RGB',(1920,1080),'navy').save(bg)
            render_graphic(bg,out,self.card,gameweek=13)
            with Image.open(out) as image: self.assertEqual(image.size,(1920,1080))
            with self.assertRaises(ValueError): valid_template(bg)
            with patch('day3_fixture.get_template',side_effect=ValueError('wrong asset')):
                with self.assertRaises(ValueError): render_publishable(out,self.card,tmp)
