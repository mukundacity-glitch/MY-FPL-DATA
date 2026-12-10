import unittest
from fpl_vortex_core.benchmark.matched_incumbents import compare


class MatchedTests(unittest.TestCase):
    def setUp(self):
        key = dict(gameweek=15, fixture_id=101, player_id=7)
        self.a = dict(origin_gw=15, season="26-27", rules_version="2026", input_sha256="a"*64,
            model_version="a", data_cutoff="2026-12-06T10:00Z", forecast_at="2026-12-06T11:00Z",
            deadline="2026-12-09T11:00Z", rows=[dict(key,xpts=4)])
        self.b = dict(self.a, model_version="b", rows=[dict(key,xpts=5),dict(key,fixture_id=102,xpts=2)])
        self.y = dict(season="26-27",rules_version="2026",source_sha256="c"*64,
                      rows=[dict(key,points=6,settled=True)])
    def test_common_only(self):
        r = compare(self.a,self.b,self.y)[1]
        self.assertEqual((r["paired"],r["right_only"],r["left_mae"],r["right_rmse"]), (1,1,2,1))
    def test_no_imputation(self):
        r = compare(self.a,self.b,dict(self.y,rows=[]))[1]
        self.assertIsNone(r["left_mae"])
        self.assertEqual(r["awaiting_outcome"],1)
    def test_rejections(self):
        for update in (dict(input_sha256="b"*64),dict(data_cutoff="2026-12-05T10:00Z"),
                       dict(forecast_at=self.b["deadline"]), dict(rows=self.b["rows"]*2),
                       dict(rows=[dict(self.a["rows"][0],xpts=float("nan"))])):
            with self.subTest(update=update), self.assertRaises(ValueError):
                compare(self.a,dict(self.b,**update),self.y)
        with self.assertRaises(ValueError):
            compare(self.a,self.b,dict(self.y,rows=[dict(self.y["rows"][0],settled=False)]))
