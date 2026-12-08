import copy
import json
import unittest
from pathlib import Path
from fpl_vortex_core.contracts.release_policy import admit_forecast, admit_render

ROOT = Path(__file__).resolve().parents[2]
class ReleasePolicyTests(unittest.TestCase):
    def setUp(self):
        self.policy = json.loads((ROOT/"configs/master_settings.yaml").read_text())
        self.snapshot = dict(season="2026-27", gameweek=16, snapshot_id="a"*64,
            forecast_mode="pre_deadline", data_cutoff_timestamp="2026-12-10T09:00:00Z",
            generated_at="2026-12-10T09:15:00Z", target_deadline="2026-12-12T09:00:00Z",
            valid_until="2026-12-10T21:00:00Z",
            quality=dict(release_status="validated", team_forecast_status="validated",
                player_forecast_status="validated", decision_status="validated", missing_sources=[]))
    def admit(self):
        return admit_forecast(self.snapshot, now="2026-12-10T10:00:00Z",
            expected_season="2026-27", expected_gameweek=16, policy=self.policy)
    def enable_for_test(self):
        self.policy.update(mode="production", production_release_enabled=True)
        self.policy["forecast"]["current_source_max_age_hours"] = {"official": 6}
        self.snapshot["sources"] = [dict(source_id="official", evidence_class="point_in_time",
            sha256="e"*64, observed_at="2026-12-10T09:00:00Z", effective_at="2026-12-10T09:00:00Z")]
    def test_default_blocks_release(self):
        with self.assertRaisesRegex(ValueError,"Production release disabled"):
            self.admit()
    def test_fresh_validated(self):
        self.enable_for_test()
        self.assertEqual(self.admit(),"a"*64)
    def test_no_old_gameweek(self):
        self.enable_for_test()
        self.snapshot["gameweek"]=15
        with self.assertRaisesRegex(ValueError,"Wrong gameweek"):
            self.admit()
    def test_no_stale_data(self):
        self.enable_for_test()
        self.snapshot["data_cutoff_timestamp"]="2026-12-09T09:00:00Z"
        with self.assertRaisesRegex(ValueError,"Stale input data"):
            self.admit()
    def test_no_research_release(self):
        self.enable_for_test()
        self.snapshot["quality"]["player_forecast_status"]="research_only"
        with self.assertRaisesRegex(ValueError,"Unvalidated"):
            self.admit()
    def test_no_legacy_graphics(self):
        args=dict(snapshot_id="a"*64, gameweek=16, model_version="v1",
            design_digest="b"*64, template_digest="c"*64, run_id="run1",
            run_started_at="2026-12-10T10:00:00Z")
        receipt=dict(snapshot_id=args["snapshot_id"], gameweek=16, model_version="v1",
            design_sha256="b"*64, template_sha256="c"*64, run_id="run1",
            artifact_sha256="d"*64, rendered_at="2026-12-10T10:05:00Z", qa_passed=True,
            origin="fresh_render")
        self.assertEqual(admit_render(receipt, **args),"d"*64)
        receipt["origin"]="legacy"
        with self.assertRaisesRegex(ValueError,"Legacy or cached"):
            admit_render(receipt, **args)
