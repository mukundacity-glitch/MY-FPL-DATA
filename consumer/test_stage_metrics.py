import gzip
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

try:
    from .stage_metrics import stage
except ImportError:
    from stage_metrics import stage


class MetricPublisherTests(TestCase):
    def test_no_decision_dependency(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc = dict(metadata=dict(start_gameweek=16, settled_history_gameweeks=list(range(1,16))),
                       roster=[dict(player_id=1, player_code=42)], decisions={},
                       tables=dict(team_fixture=[], player_gameweek=[
                           dict(player_id=1, gameweek=16, expected_minutes=60, analytical_xpts=3,
                                coverage="complete")]))
            raw = json.dumps(doc).encode()
            receipt = dict(forecast_sha256=hashlib.sha256(raw).hexdigest())
            (root/"receipt.json").write_text(json.dumps(receipt))
            (root/"current-predictions.json").write_bytes(raw)
            with patch("stage_metrics.read_metrics", return_value=(receipt,doc)):
                stage(root,root/"out")
                view=json.loads((root/"out/planning.json").read_bytes())
                self.assertEqual(view["players"][0]["xpts_per_minute"], .05)
                self.assertEqual(gzip.decompress((root/"out/current-predictions.json.gz").read_bytes()),raw)
                self.assertFalse((root/"out/scenarios.json").exists())
                doc["metadata"]["settled_history_gameweeks"].append(16)
                with self.assertRaisesRegex(ValueError,"history"):
                    stage(root,root/"bad")

    def test_stages_scenarios_json_when_present(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc = dict(metadata=dict(start_gameweek=16, settled_history_gameweeks=list(range(1,16))),
                       roster=[dict(player_id=1, player_code=42)], decisions={},
                       tables=dict(team_fixture=[], player_gameweek=[
                           dict(player_id=1, gameweek=16, expected_minutes=60, analytical_xpts=3,
                                coverage="complete")]))
            raw = json.dumps(doc).encode()
            receipt = dict(forecast_sha256=hashlib.sha256(raw).hexdigest())
            (root/"receipt.json").write_text(json.dumps(receipt))
            (root/"current-predictions.json").write_bytes(raw)
            scenarios = dict(schema="fpl_data_scenarios_v1", status="ready",
                             scenarios=[dict(scenario_id=1, weight=1.0)])
            (root/"scenarios.json").write_text(json.dumps(scenarios))
            with patch("stage_metrics.read_metrics", return_value=(receipt,doc)):
                stage(root, root/"out")
            staged = json.loads((root/"out/scenarios.json").read_bytes())
            self.assertEqual(staged["schema"], "fpl_data_scenarios_v1")
            self.assertEqual(staged["scenarios"][0]["weight"], 1.0)

    def test_rejects_unverified_scenarios_json(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc = dict(metadata=dict(start_gameweek=16, settled_history_gameweeks=list(range(1,16))),
                       roster=[dict(player_id=1, player_code=42)], decisions={},
                       tables=dict(team_fixture=[], player_gameweek=[
                           dict(player_id=1, gameweek=16, expected_minutes=60, analytical_xpts=3,
                                coverage="complete")]))
            raw = json.dumps(doc).encode()
            receipt = dict(forecast_sha256=hashlib.sha256(raw).hexdigest())
            (root/"receipt.json").write_text(json.dumps(receipt))
            (root/"current-predictions.json").write_bytes(raw)
            (root/"scenarios.json").write_text(json.dumps(dict(schema="other")))
            with patch("stage_metrics.read_metrics", return_value=(receipt,doc)):
                with self.assertRaisesRegex(ValueError, "scenarios.json"):
                    stage(root, root/"out")
