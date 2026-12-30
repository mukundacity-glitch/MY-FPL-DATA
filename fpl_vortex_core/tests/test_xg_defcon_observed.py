import unittest
from fpl_vortex_core.adapters.xg_defcon_observed import observed_report


def example():
    return {'teams':[{'id':3}], 'elements':[
        dict(id=i,team=3,element_type=i,expected_goals=g,expected_assists='0.25',
             goals_scored=int(i==3),minutes=m,defensive_contribution=a)
        for i,g,m,a in [(1,'0',90,85),(2,'1.5',90,12),(3,'1.5',45,3),(4,'0',0,0)]]}


class ObservedReport(unittest.TestCase):
    def test_report(self):
        row = observed_report(example())['teams'][0]
        self.assertEqual((row['xg_total'],row['xa_total'],row['goals'],row['top_share']), (3,1,1,50))
        self.assertEqual(row['top_xg_ids'],[2,3])
        self.assertEqual(row['actions_by_position'],{'DEF':12,'MID':3,'FWD':0})
        self.assertEqual(row['top_actions_ids'],[2,3,4])
        self.assertEqual(row['actions_per90'],10)
    def test_component_mode(self):
        b=example()
        for p in b['elements']:
            p.pop('defensive_contribution')
            p.update(clearances_blocks_interceptions=2,tackles=1,recoveries=4)
        self.assertEqual(observed_report(b)['teams'][0]['actions'],3+7+7)
    def test_bad_inputs(self):
        for field,v in [('expected_goals','NaN'),('defensive_contribution',None),
                        ('element_type',5),('minutes',-1),('team',999),('id',1)]:
            b=example(); b['elements'][1][field]=v
            with self.subTest(field=field),self.assertRaises(ValueError):observed_report(b)
    def test_zero_exposure(self):
        b=example()
        for p in b['elements']: p.update(minutes=0,defensive_contribution=0,expected_goals='0',expected_assists='0',goals_scored=0)
        row=observed_report(b)['teams'][0]
        self.assertIsNone(row['actions_per90'])
        self.assertEqual(row['top_share'],0.)
