import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from fpl_vortex_core.ingestion.point_in_time import load_as_of
from fpl_vortex_core.benchmark.metrics import mae, rmse, log_loss, block_ci
from fpl_vortex_core.benchmark.promotion import team_gate
from fpl_vortex_core.media.voice import load_profile

ROOT = Path(__file__).resolve().parents[2]
class ScaffoldTests(unittest.TestCase):
    def test_schema(self):
        from jsonschema import Draft202012Validator
        Draft202012Validator.check_schema(json.loads((ROOT/"schemas/master_forecast.schema.json").read_text()))
    def test_metrics(self):
        self.assertEqual(mae([(2,1),(3,1)]),1.5)
        self.assertAlmostEqual(rmse([(2,1),(3,1)]),2.5**.5)
        self.assertLess(log_loss([(.9,1)]),log_loss([(.2,1)]))
        self.assertEqual(block_ci([[1],[1]],100),(1,1))
    def test_future_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            payload={"a":1}
            digest=hashlib.sha256(b'{"a":1}').hexdigest()
            obj={"observed_at":"2026-01-02T00:00:00Z","effective_at":"2026-01-01T00:00:00Z","evidence_class":"original","payload":payload,"sha256":digest}
            (p/"x.json").write_text(json.dumps(obj))
            with self.assertRaises(ValueError):
                load_as_of(p,"2026-01-02T00:00:00Z")
            self.assertEqual(load_as_of(p,"2026-01-03T00:00:00Z")["payload"],payload)
            obj["sha256"]="wrong"
            (p/"x.json").write_text(json.dumps(obj))
            with self.assertRaises(ValueError):
                load_as_of(p,"2026-01-03T00:00:00Z")
    def test_voice(self):
        p=ROOT/"configs/voice_narration.yaml"
        self.assertEqual(load_profile(p,"wc_blueprint")["rate"],"+16%")
        self.assertEqual(load_profile(p,"ordinary")["rate"],"+7%")
    def test_gate(self):
        report=dict(matched_fixtures=100,gameweeks=10,coverage_complete=True,relative_cs_logloss_gain=.01,cs_brier_delta=0,goal_rmse_delta=.02,paired_ci_lower=.001,point_in_time_verified=True)
        self.assertTrue(team_gate(report))
        report["coverage_complete"]=False
        self.assertFalse(team_gate(report))
if __name__ == "__main__":
    unittest.main()
