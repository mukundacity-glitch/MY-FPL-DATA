import unittest
from datetime import datetime,timedelta,timezone
from dashboard import SHEETS
from publish_telegram_graphics import choose

class TestTelegramGraphics(unittest.TestCase):
    def test_rotation_and_duplicate_protection(self):
        now=datetime(2026,12,2,17,tzinfo=timezone.utc)
        p={'gameweek':14,'model_production_flags':{'phase10_decision_release_ready':True},
           'sheets':{name:{'headers':['name'],'rows':[[name]]} for name in SHEETS}}
        first,key=choose(p,{},now)
        self.assertEqual(first,SHEETS[0])
        state={'last_attempt':now.isoformat(),'reports':{first:{'identity':key,
               'day':'2026-12-02','status':'confirmed','at':now.isoformat()}}}
        self.assertIsNone(choose(p,state,now+timedelta(minutes=30)))
        self.assertEqual(choose(p,state,now+timedelta(minutes=60))[0],SHEETS[1])
        self.assertNotEqual(choose(p,state,now+timedelta(days=1))[0],first)
    def test_uncertain_report_not_replayed(self):
        now=datetime(2026,12,2,17,tzinfo=timezone.utc)
        p={'gameweek':14,'sheets':{name:{'headers':['name'],'rows':[[name]]} for name in SHEETS}}
        first,key=choose(p,{},now)
        state={'reports':{first:{'identity':key,'status':'attempted'}}}
        p['gameweek']=15
        self.assertNotEqual(choose(p,state,now)[0],first)
