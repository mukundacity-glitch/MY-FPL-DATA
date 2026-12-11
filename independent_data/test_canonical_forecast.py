import unittest
from vortex_forecast import compatibility_view, MODEL_REPO

class CanonicalForecastTests(unittest.TestCase):
    def setUp(self):
        self.receipt=dict(start_gameweek=15,target_deadline="2026-12-12T13:30:00Z",
            season="2026-27",calculated_at="2026-12-11T12:00:00+00:00",
            engine_commit="a"*40,provider_commit="b"*40,forecast_sha256="c"*64,
            run_id="123",run_attempt="1",scope="verified_live_draft_no_consumer_activation")
        self.doc=dict(roster=[dict(player_id=1,player_code=100,team_id=2),
            dict(player_id=2,player_code=200,team_id=3)],
            tables={"player_gameweek":[
                dict(player_id=1,gameweek=15,coverage="complete",analytical_xpts=5.2,expected_minutes=78),
                dict(player_id=2,gameweek=15,coverage="pending",analytical_xpts=None,expected_minutes=None),
                dict(player_id=1,gameweek=16,coverage="complete",analytical_xpts=6,expected_minutes=90)]})

    def test_same_edition_no_recalculation(self):
        model,receipt=compatibility_view(self.doc,self.receipt,15,"2026-12-12T13:30:00Z")
        self.assertEqual(model["season"],"2026/27")
        self.assertEqual(model["snapshot"]["players"][0],dict(id=1,code=100,teamId=2))
        self.assertEqual(model["predictions"][0]["gameweeks"][0]["points"],5.2)
        self.assertEqual(model["predictions"][0]["gameweeks"][0]["expectedMinutes"],78)
        self.assertIsNone(model["predictions"][1]["gameweeks"][0]["points"])
        self.assertEqual(receipt["repository"],MODEL_REPO)
        self.assertEqual(receipt["sha256"],self.receipt["forecast_sha256"])

    def test_reject_other_gameweek(self):
        with self.assertRaisesRegex(ValueError,"requested gameweek"):
            compatibility_view(self.doc,self.receipt,16)

    def test_reject_changed_deadline(self):
        with self.assertRaisesRegex(ValueError,"deadline differs"):
            compatibility_view(self.doc,self.receipt,15,"2026-12-12T14:30:00Z")

    def test_reject_missing_player(self):
        self.doc["tables"]["player_gameweek"].pop(1)
        with self.assertRaisesRegex(ValueError,"Incomplete forecast roster"):
            compatibility_view(self.doc,self.receipt,15)
