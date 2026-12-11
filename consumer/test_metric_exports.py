import unittest
from metric_exports import metric_views

class MetricViewsTests(unittest.TestCase):
    def test_exact_views_and_nulls(self):
        weekly=[dict(player_id=4,gameweek=15,coverage="complete",analytical_xpts=5.2,
            expected_minutes=76,expected_goals=.4,expected_assists=.2,start_any_probability=.9),
            dict(player_id=4,gameweek=16,coverage="pending",analytical_xpts=None,
            expected_minutes=None,expected_goals=None,expected_assists=None,start_any_probability=None)]
        team=dict(fixture_id=1,gameweek=15,home_team_id=1,away_team_id=2,
                  home_win_probability=.5,draw_probability=.3,away_win_probability=.2)
        for side in ("home","away"):
            team.update({f"attack_fdr_{side}":2,f"defence_fdr_{side}":4,
                         f"overall_fdr_{side}":3,f"{side}_clean_sheet_probability":.3,
                         f"model_lambda_{side}":1.4})
        doc={"tables":{"player_gameweek":weekly,"player_fixture":[dict(player_id=4,fixture_id=1,
            gameweek=15,defcon_points=.6)],"team_fixture":[team],"player_horizon":[{"player_id":4}]}}
        views={name:(unit,rows) for name,unit,rows in metric_views(doc)}
        self.assertEqual(views["xpts"][1][0]["value"],5.2)
        self.assertAlmostEqual(views["xgi"][1][0]["value"],.6)
        self.assertIsNone(views["xgi"][1][1]["value"])
        self.assertEqual(views["fdr"][1][0]["overall_fdr"],3)
        self.assertEqual(views["fdr"][1][1]["opponent_id"],1)
        self.assertEqual(views["defcon"][1][0]["value"],.6)
        self.assertEqual(len(views),12)
    def test_missing_metric_not_invented(self):
        with self.assertRaises(KeyError):
            list(metric_views({"tables":{"player_gameweek":[{"player_id":1,"gameweek":1,"coverage":"complete"}]}}))


    def test_full_export_readback_and_manifest(self):
        import hashlib
        import json
        import pyarrow.parquet as pq
        from metric_exports import write_views
        import test_verify_forecast as fixture
        case=fixture.ForecastEditionTests()
        case.setUp()
        try:
            row=case.doc["tables"]["player_gameweek"][0]
            row.update(expected_goals=.4,expected_assists=.2,start_any_probability=.9)
            case.doc["tables"]["player_fixture"][0]["defcon_points"]=.6
            case.doc["decisions"]["picks"]=[{}]
            case.write()
            receipt_path=case.root/"receipt.json"
            receipt=json.loads(receipt_path.read_bytes())
            receipt.update(engine_commit="a"*40,run_id="1",run_attempt="1")
            receipt_path.write_text(json.dumps(receipt))
            hashes=write_views(case.root,now=case.now)
            self.assertEqual(len(hashes),40)
            directory=case.root/"metrics"
            manifest=json.loads((directory/"manifest.json").read_bytes())
            self.assertEqual(manifest["sha256"],hashes)
            for name,digest in hashes.items():
                self.assertEqual(hashlib.sha256((directory/name).read_bytes()).hexdigest(),digest)
            rows=json.loads((directory/"xpts.json").read_bytes())["rows"]
            self.assertEqual(pq.read_table(directory/"xpts.parquet").to_pylist(),rows)
            self.assertEqual(rows[0]["value"],5)
            with self.assertRaisesRegex(ValueError,"already exists"):
                write_views(case.root,now=case.now)
        finally:
            case.doCleanups()
