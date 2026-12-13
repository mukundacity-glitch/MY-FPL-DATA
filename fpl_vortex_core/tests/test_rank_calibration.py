import unittest
from datetime import datetime,timedelta,timezone
from fpl_vortex_core.decision_engine.rank_calibration import fit,predict

class CalibrationTests(unittest.TestCase):
    def test_chronology_and_calibration(self):
        cohort=dict(target_rank=10000,horizon=5,rules_version="test",model_version="test",field_scope="test")
        def rows(offset):
            start=datetime(2025,1,1,tzinfo=timezone.utc)+timedelta(days=offset)
            return [dict(cohort,case_id=f"{offset}:{i}",raw_probability=.8 if i%2 else .2,
                         reached_target=bool(i%2),forecast_at=(start+timedelta(days=i//10)).isoformat(),
                         target_deadline=(start+timedelta(days=i//10+1)).isoformat(),
                         settled_at=(start+timedelta(days=i//10+2)).isoformat()) for i in range(100)]
        train,hold=rows(0),rows(40)
        model=fit(train,hold,cohort=cohort)
        self.assertTrue(model["improved_both"])
        self.assertEqual(predict(model,.8),1)
        self.assertFalse(model["promotion_allowed"])
        with self.assertRaises(ValueError):
            fit(train,rows(1),cohort=cohort)
