import gzip
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fpl_vortex_core.benchmark.fdr_cycle import canonical, cycle, evaluate, freeze, read_frozen


def sample():
    common = dict(gameweek=14, fixture_id=101, kickoff_utc="2026-12-05T15:00:00Z",
                  status="research_only",draw_probability=.25)
    h = dict(common, team_id=1,opponent_id=2,venue="H",projected_goals=1.6,
             projected_goals_against=1.1,cs_probability=.3,win_probability=.5,loss_probability=.25)
    a = dict(common, team_id=2,opponent_id=1,venue="A",projected_goals=1.1,
             projected_goals_against=1.6,cs_probability=.2,win_probability=.25,loss_probability=.5)
    report = dict(season="2026-27",start_gameweek=14,model_id="test_only",mode="fresh_shadow",
                  production_release_enabled=False,source_observed_at="2026-12-05T07:00:00Z",
                  generated_at="2026-12-05T07:10:00Z",target_deadline="2026-12-05T11:00:00Z",
                  archive_sha256="a"*64,shared_contract_sha256="b"*64,predictions=[h,a])
    outcome=dict(period={"season":"2026-27"},through_gameweek=14,next_gameweek=15,
                 source_snapshot_at="2026-12-07T08:00:00Z",generated_at="2026-12-07T08:10:00Z",
                 bootstrap={"events":[dict(id=14,finished=True,data_checked=True,deadline_time=report["target_deadline"])]},
                 fixtures=[dict(id=101,event=14,team_h=1,team_a=2,team_h_score=2,
                                team_a_score=0,kickoff_time=common["kickoff_utc"],finished=True)])
    return report,outcome


class FdrCycleTests(unittest.TestCase):
    def test_immutable_pre_deadline_freeze_and_end_to_end_scoring_once(self):
        report, outcome = sample()
        raw = gzip.compress(canonical(outcome),mtime=0)
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            fid, created=freeze(report,folder,now="2026-12-05T08:00:00Z")
            self.assertTrue(created)
            self.assertEqual(read_frozen(fid,folder), report)
            trade = dict(report, generated_at="2026-12-05T09:00:00Z")
            self.assertEqual(freeze(trade,folder,now="2026-12-05T09:00:00Z"),(fid,False))
            r=cycle(folder,folder,settle_only=True,load_capture=lambda:(raw,outcome))
            self.assertEqual(len(r["scored"]),1)
            row=r["scored"][0]
            self.assertEqual(row["forecast_sha256"],fid)
            self.assertEqual(row["settlement_sha256"],hashlib.sha256(raw).hexdigest())
            self.assertAlmostEqual(row["goal_mae"],.75)
            self.assertAlmostEqual(row["cs_brier"],.265)
            self.assertTrue(row["coverage_complete"])
            self.assertFalse(row["production_release_enabled"])
            self.assertEqual(cycle(folder,folder,settle_only=True,load_capture=lambda:(raw,outcome))["scored"],[])
            (folder/"scores"/f"{fid}-1.json").write_bytes(canonical({**row,"goal_mae":0}))
            with self.assertRaisesRegex(ValueError,"failed independent recalculation"):
                cycle(folder,folder,settle_only=True,load_capture=lambda:(raw,outcome))

    def test_late_freeze_rejected_and_no_evaluation_of_open_round(self):
        report,outcome=sample()
        with TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError,"fresh pre-deadline"):
                freeze(report,Path(directory),now="2026-12-05T11:00:00Z")
        outcome["bootstrap"]["events"][0]["data_checked"]=False
        self.assertIsNone(evaluate(report,outcome,settlement_sha256="c"*64,horizon=1))

    def test_reschedule_not_scored_as_the_old_fixture(self):
        r,outcome=sample()
        outcome["fixtures"][0]["kickoff_time"]="2026-12-05T16:30:00Z"
        row=evaluate(r,outcome,settlement_sha256="c"*64,horizon=1)
        self.assertFalse(row["coverage_complete"])
        self.assertEqual(row["unmatched_forecast_fixture_ids"],[101])
        self.assertIsNone(row["goal_mae"])

    def test_forecast_mutation_refused(self):
        r,_=sample()
        with TemporaryDirectory() as directory:
            p=Path(directory)
            d,_=freeze(r,p,now="2026-12-05T08:00:00Z")
            (p/"forecasts"/f"{d}.json.gz").write_bytes(gzip.compress(b"{}"))
            with self.assertRaisesRegex(ValueError,"file changed"):
                read_frozen(d,p)

    def test_evaluator_rejects_backdated_copy_and_changed_deadline(self):
        r,outcome=sample()
        with self.assertRaisesRegex(ValueError,"not generated before"):
            evaluate({**r,"generated_at":"2026-12-05T11:00:00Z"},outcome,
                     settlement_sha256="c"*64,horizon=1)
        outcome["bootstrap"]["events"][0]["deadline_time"]="2026-12-05T12:00:00Z"
        self.assertIsNone(evaluate(r,outcome,settlement_sha256="c"*64,horizon=1))
