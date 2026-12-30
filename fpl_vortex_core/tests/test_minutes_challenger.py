from datetime import datetime, timedelta, timezone
import unittest

from fpl_vortex_core.player_math.minutes_distribution import estimate, bucket
from fpl_vortex_core.benchmark.role_shot_replay import known_rounds, replay_min_inputs, shot_design
from fpl_vortex_core.publishing.minutes_challenger_shadow import build

P = (0.5,0.2,0.3)
T = datetime(2026,8,20,tzinfo=timezone.utc)
def round_rows(day):
    return [(T+timedelta(days=day),i,(1,1.0,12),i+10,(0,.6,6)) for i in range(1,11)]

class Math(unittest.TestCase):
    def test_manual_weighted_distribution(self):
        fit=estimate([90,15,0],prior_probabilities=P,prior_weight=1,decay=.5)
        self.assertAlmostEqual(fit.p_no_appearance,1.5/2.75)
        self.assertAlmostEqual(fit.p_under_60,.7/2.75)
        self.assertAlmostEqual(fit.p_at_least_60,.55/2.75)
        self.assertAlmostEqual(fit.x_minutes,(90*.25+15*.5+24*.2+82*.3)/2.75)
        self.assertAlmostEqual(sum(fit.probabilities),1)

    def test_availability_transfers_mass_to_no_appearance(self):
        pure=estimate([90,90,60],prior_probabilities=P)
        half=estimate([90,90,60],prior_probabilities=P,availability=.5)
        self.assertAlmostEqual(half.p_no_appearance,.5+.5*pure.p_no_appearance)
        self.assertAlmostEqual(half.p_at_least_60,.5*pure.p_at_least_60)
        self.assertAlmostEqual(half.x_minutes,.5*pure.x_minutes)
        self.assertIsNone(estimate([],prior_probabilities=P))
        self.assertEqual(estimate([],prior_probabilities=P,availability=0).probabilities,(1,0,0))

    def test_missing_and_non_single_fixture_inputs_rejected(self):
        for v in (-1,91,180,float("nan"),float("inf"),59.5,True,None):
            with self.assertRaises(ValueError): bucket(v)
        self.assertEqual([bucket(x) for x in (0,1,59,60,90)],[0,1,1,2,2])
        with self.assertRaises(ValueError): estimate([90],prior_probabilities=(.3,.3,.3))

    def test_round_cutoff_and_missing_target_roster(self):
        week={1:round_rows(0),2:round_rows(7),3:round_rows(14),4:round_rows(20.9),5:round_rows(21)}
        self.assertEqual(known_rounds(week,5),[1,2,3])
        players={1:{1:30,2:0},2:{1:60,2:0},3:{1:90,2:0},4:{1:0,2:0},5:{1:80,3:90}}
        data,cov=replay_min_inputs(week,players)
        self.assertEqual(data[5][0],[((30,60,90),80)])
        self.assertEqual(cov[-1]["missing_targets"],1)
        self.assertEqual(cov[-1]["target_rows_not_known_in_prior_roster"],1)

    def test_shots_and_xg_on_target_day_are_not_features(self):
        w={i:round_rows(i*7) for i in range(1,6)}
        before=shot_design(w)
        w[5]=[(ko,h,(g,9.,99),a,(ag,8.,98)) for ko,h,(g,_,_),a,(ag,_,_) in w[5]]
        self.assertEqual(before,shot_design(w))

    def test_shadow_preserves_unknown_and_has_no_publication_gate(self):
        capture=dict(stage="OFFICIAL_DAY3_ROLE_INPUTS_ONLY",cutoff="2026-08-20T12:00:00+00:00",
            deadline="2026-08-21T12:00:00+00:00",target_gw=2,snapshot_id="fixture",history_gws=[1],
            target_fixtures=[dict(id=11,team_h=1,team_a=2,kickoff_time="2026-08-21T13:30:00+00:00")],
            source_sha256=dict.fromkeys(("bootstrap-static/","fixtures/","event/1/live/"),"1"*64),
            rows=[dict(player_id=i,team_id=1,recent_fixture_minutes=h,availability=a)
                for i,h,a in [(1,[90,60,0],1.0),(2,[90,60],None),(3,[],0.0),(4,[0],1.0)]])
        out=build(capture)
        self.assertFalse(out["production_release_enabled"])
        self.assertIsNone(out["rows"][1]["forecast"])
        self.assertEqual(out["rows"][2]["forecast"]["p_no_appearance"],1)
        self.assertIsNone(out["rows"][3]["forecast"])
        with self.assertRaises(ValueError): build({**capture,"deadline":capture["cutoff"]})
        blank=build({**capture,"target_fixtures":[]})
        self.assertEqual(blank["counts"],{"blank_double_or_pending_fixture":4})
        self.assertTrue(all(r["forecast"] is None for r in blank["rows"]))

if __name__=="__main__":
    unittest.main()
