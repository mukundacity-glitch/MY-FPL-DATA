from copy import deepcopy
from pathlib import Path
import gzip
from hashlib import sha256
import json
import unittest

from fpl_vortex_core.ingestion.gameweek_clock import classify
from fpl_vortex_core.ingestion.official_team_feed import coherent_schedule
from fpl_vortex_core.ingestion.point_in_time import instant

PATH=Path(__file__).resolve().parents[2]/"fpl_vortex_core/tests/fixtures/independent_archive_4a18831.json.gz"
STAMP=instant("2026-12-08T12:00:00Z")


class GameweekClockTests(unittest.TestCase):
    def setUp(self):
        raw=PATH.read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), "4a18831a1d109ef92b549223c6ef0f06776fa1d0d45b56460041104096d4b707")
        self.archive=json.loads(gzip.decompress(raw))
        self.fixtures=deepcopy(self.archive["fixtures"])
        self.rounds,self.target=coherent_schedule(self.archive["bootstrap"],self.fixtures,observed=STAMP)

    def test_official_window_is_distinct_from_completions(self):
        r=classify(self.rounds,self.target,self.fixtures,observed=STAMP)
        self.assertEqual((r["last_consecutive_complete"],r["last_confirmed_complete"],r["next_gameweek"]),(14,14,15))
        self.assertEqual(r["next_deadline_utc"],"2026-12-12T13:30:00+00:00")
        self.assertEqual(r["forecast_windows"][2]["gameweeks"],[15,16,17,18,19])

    def test_conflicting_finalization_is_never_scored_and_does_not_shift_target(self):
        row=next(f for f in self.fixtures if f["event"]==13)
        row["finished"]=False
        row["finished_provisional"]=True
        r=classify(self.rounds,self.target,self.fixtures,observed=STAMP)
        self.assertEqual(r["rounds"][12]["status"],"conflicting_finalization")
        self.assertEqual(r["unfinished_after_deadline"],[13])
        self.assertEqual(r["last_consecutive_complete"],12)
        self.assertEqual(r["last_confirmed_complete"],14)
        self.assertEqual(r["next_gameweek"],15)

    def test_unscheduled_fixtures_do_not_appear_in_any_projection_window(self):
        r=next(f for f in self.fixtures if f["event"]==15)
        r["event"],r["kickoff_time"]=None,None
        result=classify(self.rounds,self.target,self.fixtures,observed=STAMP)
        self.assertIn(r["id"],result["unassigned_fixture_ids"])
        self.assertEqual(result["forecast_windows"][0]["assigned_fixtures"],9)
        self.assertEqual(result["rounds"][14]["status"],"next")

    def test_all_final_scorelines_are_not_official_settlement_without_confirmation(self):
        self.rounds[14]["data_checked"]=False
        r=classify(self.rounds,self.target,self.fixtures,observed=STAMP)
        self.assertEqual(r["last_confirmed_complete"],13)
        self.assertEqual(r["rounds"][13]["status"],"awaiting_official_settlement")
