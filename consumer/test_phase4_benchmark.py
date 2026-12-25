"""Regression tests for the new isolated Phase 4 benchmark."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import unittest

try:
    from .evaluate_forecasts import canonical
    from .phase4_benchmark import V3, V5, match_predictions, pinned
    from .phase4_paired_score import score_pair
except ImportError:
    from evaluate_forecasts import canonical
    from phase4_benchmark import V3, V5, match_predictions, pinned
    from phase4_paired_score import score_pair

ROOT=Path(__file__).resolve().parents[1]


def fixture():
    return dict(gameweek=16,player_id=1,fixture_id=155,team_id=1,xpts=4.,expected_minutes=80.)


def example():
    left=fixture()
    right=dict(left,xpts=3.,expected_minutes=75.)
    pair=match_predictions([left],[right])
    doc=dict(metadata=dict(scope="prospective_paired_research_no_consumer_activation",
            v3_model=V3,v5_model=V5,scoring_season="2026-27",season="2026-27",
            promotion_allowed=False,production_release_enabled=False,origin_gameweek=16,through_gameweek=16,
            information_cutoff="2026-12-18T09:00:00+00:00",calculated_at="2026-12-18T09:01:00+00:00",
            deadline="2026-12-19T11:00:00+00:00",input_sha256="a"*64),
        player_fixture=pair,player_gameweek=[dict(player_id=1,gameweek=16,team_id=1,
            position=3,fixture_ids=[155],coverage="complete",v3_xpts=4.,v5_xpts=3.,
            v3_xmins=80.,v5_xmins=75.,official_ep_next=3.5)])
    outcome=dict(season="2026-27",gameweek=16,deadline=doc["metadata"]["deadline"],
        settled_at="2026-12-22T00:00:00+00:00",players=[dict(player_id=1,fixture_ids=[155],
            total_points=5,minutes=90)],fixtures=[dict(id=155,event=16,team_h=1,team_a=2)])
    return doc,{16:dict(payload=outcome,sha256=sha256(canonical(outcome)).hexdigest())}


class Phase4Tests(unittest.TestCase):
    def test_matched_identity(self):
        row=fixture()
        pair=match_predictions([row],[dict(row,xpts=5.)])
        self.assertEqual(pair[0]["v3_xpts"],4.)
        self.assertEqual(pair[0]["v5_xpts"],5.)

    def test_mismatched_duplicate_or_invalid_prediction(self):
        row=fixture()
        for left,right in (([row],[]),([row,row],[row]),
                ([row],[dict(row,team_id=2)]),([row],[dict(row,xpts=float("nan"))]),
                ([row],[dict(row,expected_minutes=91)]),([row],[dict(row,fixture_id=99)])):
            with self.subTest(right=right),self.assertRaises(ValueError):
                match_predictions(left,right)

    def test_real_archive_pin_exists(self):
        self.assertTrue(pinned(ROOT,"forecast_archive/settlements/2026-27/gw15.json.gz").is_file())

    def test_paired_metrics(self):
        doc,outcomes=example()
        report=score_pair(doc,outcomes,1)
        self.assertEqual(report["coverage"]["matched_players"],1)
        self.assertEqual(report["metrics"]["v3_xpts"]["mae"],1.)
        self.assertEqual(report["metrics"]["v5_xpts"]["mae"],2.)
        self.assertEqual(report["metrics"]["v3_xmins"]["mae"],10.)
        self.assertEqual(report["metrics"]["v5_xmins"]["mae"],15.)
        self.assertFalse(report["promotion_allowed"])

    def test_deadline_and_horizon(self):
        doc,outcomes=example()
        with self.assertRaises(ValueError):
            score_pair(doc,outcomes,3)
        doc["metadata"]["calculated_at"]=doc["metadata"]["deadline"]
        with self.assertRaises(ValueError):
            score_pair(doc,outcomes,1)

    def test_tampered_outcome(self):
        doc,outcomes=example()
        outcomes[16]["payload"]["players"][0]["total_points"]=100
        with self.assertRaises(ValueError):
            score_pair(doc,outcomes,1)

    def test_changed_fixture_is_excluded(self):
        doc,outcomes=example()
        s=outcomes[16]["payload"]
        s["fixtures"][0]["id"]=156
        s["players"][0]["fixture_ids"]=[156]
        outcomes[16]["sha256"]=sha256(canonical(s)).hexdigest()
        r=score_pair(doc,outcomes,1)
        self.assertEqual(r["coverage"]["changed_fixture_or_club"],1)
        self.assertIsNone(r["metrics"]["v3_xpts"]["mae"])

    def test_pending_not_scored(self):
        doc,outcomes=example()
        doc["player_gameweek"][0]["coverage"]="pending"
        r=score_pair(doc,outcomes,1)
        self.assertEqual(r["coverage"]["pending_prediction"],1)
        self.assertEqual(r["metrics"]["v5_xpts"]["matched"],0)

    def test_weekly_numeric_mismatch_rejected(self):
        doc,outcomes=example()
        doc["player_gameweek"][0]["v3_xpts"]=9
        with self.assertRaisesRegex(ValueError,"numeric totals"):
            score_pair(doc,outcomes,1)
