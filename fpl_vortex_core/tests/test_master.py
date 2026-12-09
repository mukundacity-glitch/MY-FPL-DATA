from collections import Counter
import copy
import gzip
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from fpl_vortex_core.master import PROFILE, export, normalize_team_sources, read
from fpl_vortex_core.ingestion.point_in_time import instant

ROOT = Path(__file__).resolve().parents[2]
PINS = json.loads((ROOT/"historical_evidence/phase1_validation/master_v3_source_pins.json").read_bytes())
SCHEDULE = ROOT/"independent_data/archive/latest.json.gz"


class MasterEngineTests(unittest.TestCase):
    def test_reject_missing_and_mixed_team_editions(self):
        def row(kind):
            return dict(fixture_id=141,gameweek=15,home_team_id=1,away_team_id=2,
                        model_version=PROFILE[kind],is_pre_deadline_data=True,
                        data_snapshot_timestamp="2026-12-08T08:30:00Z",
                        forecast_timestamp="2026-12-08T09:00:00Z",source_timestamp="2026-12-08T09:00:00Z")
        groups = {"team_fdr":[row("team_fdr")],"team_probabilities":[row("team_probabilities")],
                  "team_projected_goals":[row("team_goals")]}
        schedule = dict(fixtures=[dict(id=141,event=15,team_h=1,team_a=2,finished=False,
                started=False,team_h_score=None,team_a_score=None,kickoff_time="2026-12-12T15:00:00Z")],
                bootstrap=dict(events=[dict(id=15,deadline_time="2026-12-12T13:30:00Z")]))
        opts = dict(start=15,season="2026-27",archived_at=instant("2026-12-08T09:25:00Z"),
                    fixture_generated_at=instant("2026-12-08T09:00:00Z"))
        with self.assertRaisesRegex(ValueError,"Missing original team component"):
            normalize_team_sources({"team_fdr":groups["team_fdr"]},schedule,**opts)
        mix = copy.deepcopy(groups)
        mix["team_fdr"][0]["forecast_timestamp"] = "2026-12-08T09:01:00Z"
        with self.assertRaisesRegex(ValueError,"same Vortex snapshot"):
            normalize_team_sources(mix,schedule,**opts)
        with self.assertRaisesRegex(ValueError,"different forecast generations"):
            normalize_team_sources(groups,schedule,**{**opts,"fixture_generated_at":instant("2026-12-08T09:10:00Z")})
        bad = copy.deepcopy(schedule)
        bad["fixtures"][0]["team_h_score"]=2
        with self.assertRaisesRegex(ValueError,"finished fixture data"):
            normalize_team_sources(groups,bad,**opts)

    def test_real_source_unified_with_original_optimizer(self):
        if not (source := os.environ.get("FPL_DAY1_V3_SOURCE_DIR")):
            self.skipTest("requires authorized original forecast archive")
        with TemporaryDirectory() as d:
            bundle = export(ROOT,source,PINS,SCHEDULE,d)
            doc = read(bundle, expected_sha256=bundle.name)
            self.assertFalse(doc["metadata"]["production_release_enabled"])
            self.assertEqual(doc["metadata"]["selected_math"], PROFILE)
            if (Path(source)/"fixture_context_phase2.json").is_file():
                self.assertEqual(doc["metadata"]["prepared_team_inputs"]["context_comparisons"],2880)
            self.assertEqual({k:len(v) for k,v in doc["tables"].items()},
                             dict(player_fixture=3395,player_gameweek=679,player_horizon=1358,
                                  team_fixture=480,team_horizon=100))
            pts = {p["player_id"]:p["analytical_xpts"] for p in doc["tables"]["player_gameweek"]}
            fh = doc["decisions"]["generic_free_hit_draft"]
            self.assertEqual(Counter(p["position"] for p in fh["squad"]),dict(GK=2,DEF=5,MID=5,FWD=3))
            self.assertAlmostEqual(fh["captain_adjusted_xpts"],
                                   sum(pts[p["id"]] for p in fh["starting_xi"])+pts[fh["captain"]["id"]])
            self.assertEqual(doc["decisions"]["wildcard_status"],"blocked_missing_compatible_six_week_inputs")
            path = bundle/"team_fixture.parquet"
            path.write_bytes(path.read_bytes()+b" ")
            with self.assertRaisesRegex(ValueError,"Parquet receipt mismatch"):
                read(bundle,expected_sha256=bundle.name)

    def test_rejects_re_pinned_but_arithmetically_inconsistent_team_sources(self):
        if not (source := os.environ.get("FPL_DAY1_V3_SOURCE_DIR")):
            self.skipTest("requires authorized original forecast archive")
        raw = {key: json.loads((Path(source)/(key+".json")).read_bytes())
                 for key in ("team_fdr","team_probabilities","team_projected_goals")}
        schedule=json.loads(gzip.decompress(SCHEDULE.read_bytes()))
        meta=json.loads((Path(source)/"manifest.json").read_bytes())
        args=dict(start=meta["gameweek"],season=meta["season"],archived_at=instant(meta["forecast_timestamp"]),
                  fixture_generated_at=instant(raw["team_fdr"][0]["forecast_timestamp"]))
        bad=copy.deepcopy(raw)
        bad["team_projected_goals"][0]["context_home_multiplier"] *= 1.1
        with self.assertRaisesRegex(ValueError,"Selected Vortex team source values conflict"):
            normalize_team_sources(bad,schedule,**args)
        inconsistent=copy.deepcopy(raw)
        inconsistent["team_fdr"][0]["attack_fdr_home"] += .01
        with self.assertRaisesRegex(ValueError,"attack_fdr_home mismatch"):
            normalize_team_sources(inconsistent,schedule,**args)
