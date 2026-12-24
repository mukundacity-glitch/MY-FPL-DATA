import importlib.util
import unittest
AVAILABLE=all(importlib.util.find_spec(k) for k in ('numpy','scipy','sklearn'))
if AVAILABLE:from elite_promotion_gate import evaluate
@unittest.skipUnless(AVAILABLE,'optional isolated research dependencies not installed')
class GateTests(unittest.TestCase):
    def test_empty_gate_withholds(self):
        r=evaluate([]);self.assertFalse(r['production_activation']);self.assertEqual(r['promotion_recommendation'],'WITHHOLD')
    def test_duplicate_and_postdeadline(self):
        p={'payload':{'origin_gameweek':17,'captured_at':'2026-12-24T20:00:00+00:00','deadline':'2026-12-26T11:00:00+00:00','code_sha256':{}},'sha256':'x'}
        s={'payload':{'gameweek':17,'receipt_sha256':'x','matched':2,'forecast_rows':2,'metrics':{'all':{'rows':2,'coherence_violations':0,'production_points':{'mae':2,'rmse':3},'candidate_points':{'mae':1,'rmse':2},'production_minutes':{'mae':14,'rmse':25},'candidate_minutes':{'minutes_mae':13,'minutes_rmse':24}}}}}
        with self.assertRaises(ValueError):evaluate([(p,s),(p,s)])
        p['payload']['captured_at']='2026-12-26T12:00:00+00:00'
        with self.assertRaises(ValueError):evaluate([(p,s)])
    def test_small_sample_not_promote(self):
        p={'payload':{'origin_gameweek':17,'captured_at':'2026-12-24T20:00:00+00:00','deadline':'2026-12-26T11:00:00+00:00','code_sha256':{}},'sha256':'x'}
        s={'payload':{'gameweek':17,'receipt_sha256':'x','matched':2,'forecast_rows':2,'metrics':{'all':{'rows':2,'coherence_violations':0,'production_points':{'mae':2,'rmse':3},'candidate_points':{'mae':1,'rmse':2},'production_minutes':{'mae':14,'rmse':25},'candidate_minutes':{'minutes_mae':13,'minutes_rmse':24}}}}}
        r=evaluate([(p,s)]);self.assertEqual(r['promotion_recommendation'],'WITHHOLD');self.assertFalse(r['metrics']['points_mae']['passed'])
