import json
from datetime import timedelta
from pathlib import Path
import tempfile
import unittest

try:
    from .evaluate_forecasts import freeze, unpack, score, settlement
    from . import test_verify_forecast as fixture
except ImportError:
    from evaluate_forecasts import freeze, unpack, score, settlement
    import test_verify_forecast as fixture

class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.case=fixture.ForecastEditionTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.repo=self.case.root/"repo"
        self.repo.mkdir()
        self.now=self.case.now
        self.meta=self.case.meta
        self.gw=self.meta["start_gameweek"]
        self.bootstrap={"events":[dict(id=1,deadline_time="2026-08-15T12:00:00+00:00"),
                       dict(id=self.gw,deadline_time=self.meta["target_deadline"])]}
        self.case.doc["tables"]["player_gameweek"][0].update(
            team_id=1,position="MID",expected_goals=.4,expected_assists=.2)
        self.case.write()
        receipt=self.case.root/"receipt.json"
        obj=json.loads(receipt.read_bytes())
        obj.update(engine_commit="a"*40,run_id="1",run_attempt="1")
        receipt.write_text(json.dumps(obj))

    def capture(self):
        return freeze(self.repo,self.case.root,bootstrap=self.bootstrap,now=self.now)

    def actual(self):
        r=dict(player_id=1,fixture_ids=[1],total_points=7,minutes=90,goals_scored=1,assists=0)
        team=dict(id=1,event=self.gw,team_h=1,team_a=2,team_h_score=2,team_a_score=0)
        payload=dict(season=self.meta["season"],gameweek=self.gw,deadline=self.meta["target_deadline"],
                     settled_at=(self.now+timedelta(days=2)).isoformat(),players=[r],fixtures=[team])
        return dict(sha256="c"*64,payload=payload)

    def test_selected_archive_and_actual_score(self):
        path=self.capture()
        archive=unpack(path)
        self.assertEqual(archive["payload"]["metadata"]["start_gameweek"],self.gw)
        result=score(archive,{self.gw:self.actual()},1)
        self.assertEqual(result["player"]["xpts"]["matched"],1)
        self.assertEqual(result["player"]["xpts"]["mae"],2)
        self.assertEqual(result["player"]["xmins"]["mae"],10)
        self.assertEqual(result["team"]["matched_fixtures"],1)
        self.assertFalse(result["promotion_allowed"])
        self.assertEqual(self.capture(),path)

    def test_changed_fixture_excludes_player(self):
        archive=unpack(self.capture())
        outcome=self.actual()
        outcome["payload"]["fixtures"][0]["id"]=2
        outcome["payload"]["players"][0]["fixture_ids"]=[2]
        result=score(archive,{self.gw:outcome},1)
        self.assertEqual(result["coverage"]["changed_fixture_or_club"],1)
        self.assertEqual(result["player"]["xpts"]["matched"],0)
        self.assertIsNone(result["team"]["clean_sheet_brier"])

    def test_no_partial_horizon(self):
        archive=unpack(self.capture())
        with self.assertRaisesRegex(ValueError,"Incomplete horizon"):
            score(archive,{self.gw:self.actual()},3)

    def test_pending_not_scored(self):
        archive=unpack(self.capture())
        archive["payload"]["players"][0]["coverage"]="pending"
        result=score(archive,{self.gw:self.actual()},1)
        self.assertEqual(result["coverage"]["pending_prediction"],1)
        self.assertIsNone(result["player"]["xpts"]["mae"])

    def test_no_unsettled_outcomes(self):
        event=dict(id=self.gw,finished=False,data_checked=False,
                   deadline_time=self.meta["target_deadline"])
        with self.assertRaisesRegex(ValueError,"unsettled"):
            settlement(self.repo,self.meta["season"],event,[],"a"*64,
                       lambda _route:None,self.now)

    def test_official_settlement_requires_finished_and_data_checked(self):
        # API flags, not hard-coded dates or match counts, determine settlement.
        after_deadline=self.now+timedelta(days=2)
        for finished, checked in ((False,False),(True,False),(False,True)):
            event=dict(id=self.gw,finished=finished,data_checked=checked,
                       deadline_time=self.meta["target_deadline"])
            with self.subTest(finished=finished,checked=checked):
                with self.assertRaisesRegex(ValueError,"unsettled"):
                    settlement(self.repo,self.meta["season"],event,[],"a"*64,
                               lambda _route: self.fail("Must not query unsettled outcomes"),
                               after_deadline)

    def test_provisional_fixture_cannot_be_settled(self):
        event=dict(id=self.gw,finished=True,data_checked=True,
                   deadline_time=self.meta["target_deadline"])
        fixtures=[dict(id=1,event=self.gw,finished=False,finished_provisional=True,
                       team_h=1,team_a=2,team_h_score=2,team_a_score=0)]
        with self.assertRaisesRegex(ValueError,"Unsettled or incomplete"):
            settlement(self.repo,self.meta["season"],event,fixtures,"a"*64,
                       lambda _route: self.fail("Must not fetch provisional points"),
                       self.now+timedelta(days=2))

    def test_archive_checksum(self):
        import gzip
        path=self.capture()
        obj=json.loads(gzip.decompress(path.read_bytes()))
        obj["payload"]["end_gameweek"]=0
        path.write_bytes(gzip.compress(json.dumps(obj).encode()))
        with self.assertRaisesRegex(ValueError,"checksum"):
            unpack(path)
