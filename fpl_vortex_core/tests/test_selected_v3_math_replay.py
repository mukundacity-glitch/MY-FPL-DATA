from copy import deepcopy
import unittest
from fpl_vortex_core.benchmark.selected_v3_math_replay import RETURN_FIELDS, validate_analytical_scores, validate_recomputed_returns


class ChainedV3ReplayTests(unittest.TestCase):
    def setUp(self):
        self.stats = {r:i/10 for i,r in enumerate(RETURN_FIELDS)}
        fixture = dict(player_id=11, fixture_id=79,gameweek=15,analytical_xpts=4.25,**self.stats)
        weekly = dict(player_id=11,fixture_count=1,gameweek=15,analytical_xpts=4.25,**self.stats)
        self.t = dict(player_fixture=[fixture],player_gameweek=[weekly])
        self.calc = {(11,79):self.stats.copy()}

    def test_fixed_single_fixture_and_missing_source(self):
        out=validate_recomputed_returns(self.t,self.calc)
        self.assertEqual(out["weekly_distribution_rows_recomputed"],1)
        self.assertEqual(out["fixture_distribution_rows_recomputed"],1)
        self.assertFalse(out["multiweek_quantiles_verified"])
        with self.assertRaisesRegex(ValueError,"cover the selected"):
            validate_recomputed_returns(self.t,{})
        self.calc[11,79]["return_p50"]+=.01
        with self.assertRaisesRegex(ValueError,"differ from the selected"):
            validate_recomputed_returns(self.t,self.calc)

    def test_no_proclamation_for_double_gw_quantiles(self):
        other={**self.t["player_fixture"][0],"fixture_id":80,"analytical_xpts":3.25}
        self.t["player_fixture"].append(other)
        self.calc[11,80]=self.stats.copy()
        self.t["player_gameweek"][0].update(fixture_count=2,analytical_xpts=7.5)
        r=validate_recomputed_returns(self.t,self.calc)
        self.assertEqual(r["weekly_distribution_rows_not_recomputed"],1)
        self.assertEqual(r["weekly_distribution_rows_recomputed"],0)
        self.t["player_gameweek"][0]["analytical_xpts"]=6.0
        with self.assertRaisesRegex(ValueError,"weekly analytical sum"):
            validate_recomputed_returns(self.t,self.calc)

    def test_nine_return_metrics_cannot_be_silently_replaced(self):
        changed=deepcopy(self.t)
        changed["player_gameweek"][0]["prob_10_plus"]+=.1
        with self.assertRaisesRegex(ValueError,"weekly return distribution"):
            validate_recomputed_returns(changed,self.calc)

    def test_analytical_points_must_cover_and_match_every_fixture(self):
        self.assertEqual(validate_analytical_scores(self.t["player_fixture"],{(11,79):4.25})["analytical_fixture_rows"],1)
        for scores in ({},{(11,79):4.26}):
            with self.assertRaisesRegex(ValueError,"Recomputed analytical"):
                validate_analytical_scores(self.t["player_fixture"],scores)

    def test_archived_selected_math_matches_all_fixture_outputs(self):
        import json
        import os
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from fpl_vortex_core.benchmark.selected_v3_math_replay import run

        if not (source:=os.environ.get("FPL_DAY1_V3_SOURCE_DIR")):
            self.skipTest("requires approved original Day 3 archive and pinned role inputs")
        root=Path(__file__).resolve().parents[2]
        pins=json.loads((root/"historical_evidence/phase1_validation/master_v3_source_pins.json").read_bytes())
        with TemporaryDirectory() as tmp:
            proof=run(root,source,pins,root/"fpl_vortex_core/tests/fixtures/independent_archive_4a18831.json.gz",
                      roles_root=Path(source)/"core",output=tmp)
        self.assertEqual(proof["analytical_comparison"]["analytical_fixture_rows"],3395)
        self.assertEqual(proof["original_analytical_replay"]["mismatch_fields"],{})
        self.assertEqual(proof["weekly_and_fixture_comparison"]["weekly_distribution_rows_recomputed"],679)
        self.assertFalse(proof["live_upstream_generation_verified"])
        self.assertFalse(proof["production_release_enabled"])
