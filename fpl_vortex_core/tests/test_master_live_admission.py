import copy
import gzip
from hashlib import sha256
import json
from pathlib import Path
import unittest

from fpl_vortex_core.ingestion.master_live_admission import assess
from fpl_vortex_core.live_comparison import verify_origins
from fpl_vortex_core.master import PROFILE

ROOT=Path(__file__).resolve().parents[2]
ARCHIVE=ROOT/"fpl_vortex_core/tests/fixtures/independent_archive_4a18831.json.gz"
CHECK="2026-12-08T12:00:00Z"


class LiveMasterAdmissionTests(unittest.TestCase):
    def setUp(self):
        raw=ARCHIVE.read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), "4a18831a1d109ef92b549223c6ef0f06776fa1d0d45b56460041104096d4b707")
        self.old=json.loads(gzip.decompress(raw))
        self.boot=copy.deepcopy(self.old["bootstrap"])
        self.fixtures=copy.deepcopy(self.old["fixtures"])
        rows=[dict(fixture_id=f["id"],gameweek=f["event"],kickoff_utc=f["kickoff_time"],team_id=f[f"team_{s.lower()}"],venue=s)
              for f in self.fixtures if f["event"] and f["event"]>=15 and f["kickoff_time"] for s in ("H","A")]
        self.edition={"tables":dict(team_fixture=rows,player_gameweek=[dict(player_id=p["id"]) for p in self.boot["elements"]]),
            "metadata":dict(selected_math=PROFILE,production_release_enabled=False,model_promotion_allowed=False,season="2026-27",
                gameweek=15,target_deadline="2026-12-12T13:30:00Z",fixture_generated_at="2026-12-08T08:42:33.050545Z",
                original_forecast_frozen_at="2026-12-08T08:49:44Z")}

    def evaluate(self,clock=CHECK):
        return assess(self.edition,self.old,self.boot,self.fixtures,observed=clock)

    def test_current_match_does_not_become_new_prediction(self):
        out=self.evaluate()
        self.assertEqual(out["status"],"verified_schedule_and_roster_fields")
        self.assertFalse(out["forecast_recomputed"])
        self.assertFalse(out["production_release_enabled"])

    def test_detect_changes_and_refuse_mutated_schedule_or_stale_edition(self):
        self.boot["elements"][0]["now_cost"]+=1
        fx=next(f for f in self.fixtures if f["event"]==15)
        fx["kickoff_time"]="2026-12-12T15:55:00Z"
        out=self.evaluate("2026-12-10T10:00:00Z")
        self.assertEqual(set(out["reason_codes"]),{"official_player_information_changed","forecast_fixture_plan_changed",
                                                  "forecast_too_old"})
        self.assertEqual(out["fixture_changes"],1)
        self.assertEqual(out["changed_roster_fields"]["now_cost"],1)
        self.assertFalse(out["production_release_enabled"])

    def test_single_capture_comparison_cannot_mix_same_round_different_feeds(self):
        capture=dict(next_gameweek=15,period={"season":"2026-27"},
                     sources={"bootstrap":{"sha256":"one"},"fixtures":{"sha256":"two"}},
                     bootstrap=dict(events=[dict(id=15,is_next=True,deadline_time="2026-12-12T13:30:00Z")]))
        base=dict(season="2026-27",shared_contract_sha256="contract",target_deadline="2026-12-12T13:30:00Z",
                  production_release_enabled=False)
        team=dict(**base,start_gameweek=15,archive_sha256="archive")
        player=dict(**base,gameweek=15,provider_bootstrap_sha256="one",provider_fixtures_sha256="two")
        verify_origins(team,player,capture,capture_sha256="archive")
        for t,p in (({**team,"archive_sha256":"older"},player),
                    (team,{**player,"provider_fixtures_sha256":"different"}),
                    ({**team,"target_deadline":"2026-12-12T14:30:00Z"},
                     {**player,"target_deadline":"2026-12-12T14:30:00Z"})):
            with self.assertRaisesRegex(ValueError,"same admitted FPL snapshot"):
                verify_origins(t,p,capture,capture_sha256="archive")
