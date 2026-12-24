import importlib.util
import unittest
AVAILABLE=all(importlib.util.find_spec(k) for k in ('numpy','scipy','sklearn'))
if AVAILABLE:
    import numpy as np
    from elite_minutes import STATES,summarize,MINUTES
    from elite_reconcile_validation import reconcile
@unittest.skipUnless(AVAILABLE,'optional isolated research dependencies not installed')
class ReconciliationTests(unittest.TestCase):
    def test_soft_mean(self):
        p=np.ones(len(STATES))/len(STATES);base=summarize(p)[0]
        q=reconcile(p,70,.4);self.assertAlmostEqual(summarize(q)[0],base*.6+70*.4)
        self.assertAlmostEqual(sum(q),1);self.assertTrue(np.all(q>=0))
    def test_zero_strength_unchanged(self):
        p=np.ones(len(STATES))/len(STATES);self.assertTrue(np.array_equal(reconcile(p,10,0),p))
    def test_endpoints(self):
        p=np.ones(len(STATES))/len(STATES)
        self.assertAlmostEqual(summarize(reconcile(p,0,1))[0],0)
        self.assertAlmostEqual(summarize(reconcile(p,90,1))[0],90)
    def test_invalid(self):
        p=np.ones(len(STATES))/len(STATES)
        with self.assertRaises(ValueError):reconcile(p,91,.5)
