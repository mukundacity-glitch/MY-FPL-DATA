import unittest,tempfile
from pathlib import Path
from datetime import datetime,timedelta,timezone
from PIL import Image
from price_watch import *
class PriceWatchTests(unittest.TestCase):
    def test_two_sides_and_no_fabricated_predictions(self):
        p=[dict(id=i,name=f'P{i}',club='Club',pos='MID',price=5,gw_change=.1 if i<10 else -.1,season_change=0,net_transfers=100-i if i<10 else -i) for i in range(20)]
        rows=price_rows(p)
        self.assertEqual(len(rows),16);self.assertEqual([r[0] for r in rows],['UP']*8+['DOWN']*8)
        self.assertTrue(all(r[-2:]==[None,None] for r in rows))
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'price.png'; report={'rows':rows,'subtitle':'Test'}
            with self.assertRaises(ValueError):render(path,report)
            self.assertFalse(path.exists())
            media={('club','Club'):Image.new('RGBA',(40,40),'blue')}
            media.update({('player',r[1],r[2]):Image.new('RGBA',(40,50),'red') for r in rows})
            render(path,report,media); self.assertEqual(Image.open(path).size,(2560,1600))
            previous=path.read_bytes(); media.pop(('player',rows[0][1],rows[0][2]))
            with self.assertRaises(ValueError):render(path,report,media)
            self.assertEqual(path.read_bytes(),previous)
    def test_missing_crest_withheld(self):
        report={'rows':[['UP','Player','Club','MID',5,.1,0,100,'Confirmed rise',None,'Up',None,None]],'subtitle':'Test'}
        media={('player','Player','Club'):Image.new('RGBA',(40,50),'red')}
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'price.png'
            with self.assertRaisesRegex(ValueError,'club'):render(path,report,media)
            self.assertFalse(path.exists())
    def test_rate_only_matching_window(self):
        now=datetime(2026,12,1,tzinfo=timezone.utc);p=[dict(player_code=5,bought=100,sold=50)]
        state=rate_state(p,'season:13',now=now);self.assertIsNone(p[0]['net_per_hr'])
        p[0].update(bought=150,sold=60);rate_state(p,'season:13',state,now+timedelta(minutes=30));self.assertEqual(p[0]['net_per_hr'],80)
        rate_state(p,'season:14',state,now+timedelta(minutes=30));self.assertIsNone(p[0]['net_per_hr'])
        p[0].update(bought=2,sold=1);rate_state(p,'season:13',state,now+timedelta(minutes=30));self.assertIsNone(p[0]['net_per_hr'])
