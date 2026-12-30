from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fpl_vortex_core.adapters.day3_analytic_replay import _dc,_sources,audit,calculate_fixture_points,calculate_forecast

NOTEBOOK=Path(__file__).resolve().parents[2]/'legacy_benchmarks/v1/notebooks/DAY3_source.ipynb'


class Day3Analytic(unittest.TestCase):
    def test_pinned_numeric_slice_not_full_notebook(self):
        defs,loop=_sources(NOTEBOOK)
        self.assertNotIn('requests',loop.co_names)
        self.assertNotIn('open',loop.co_names)
        self.assertIn('_vx_phase10_bonus_rank_simulation',defs.co_names)
        self.assertIn('xpts',loop.co_names)
        with TemporaryDirectory() as d:
            p=Path(d)/'changed.ipynb';p.write_bytes(b'{}')
            with self.assertRaisesRegex(ValueError,'unpinned'):_sources(p)

    def test_defcon_minutes_mixture_and_position(self):
        pmf=[(0,.5),(90,.5)]
        self.assertEqual(_dc(10,'GK',pmf),(0.,0.))
        ed,prob=_dc(10,'DEF',pmf)
        self.assertEqual(ed,5.)
        self.assertAlmostEqual(prob,.2710351427640739)
        self.assertEqual(_dc(10,'DEF',pmf,.3),(5.,.3))
        self.assertEqual(_dc(10,'DEF',[(0,1.)]),(0.,0.))

    def test_digest_fail_closed_before_numeric_replay(self):
        with TemporaryDirectory() as d:
            (Path(d)/'manifest.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'digest mismatch'):audit(d,notebook=NOTEBOOK,core_root=d)

    def test_original_scoring_without_archived_forecast(self):
        import pandas as pd
        import math
        # Small deterministic synthetic model-input fixture, NOT a live forecast.
        # Both sides have full appearance and positive attack evidence so the
        # original joint scorer can allocate goal/assist pools and bonus.
        features=[]
        for pid, team in ((1,1),(2,2)):
            features.append(dict(player_id=pid, player_code=pid, team_id=team,
                position="DEF", expected_minutes=90., sixty_minute_probability=1.,
                appearance_probability=1., start_probability=1.,
                availability_probability=1., npxg_per90=.2, xa_per90=.2,
                fpl_assist_per_xa=1., penalty_taker_probability=0.,
                saves_per90=0., penalty_saves_per_appearance=0.,
                defcon_per90=10., defcon_probability=0., defcon_probability_override_active=False,
                yellow_cards_per_appearance=0., red_cards_per_appearance=0.,
                own_goals_per_appearance=0., penalty_misses_per_appearance=0.,
                bps_residual_per90=8., bps_residual_sd_per90=5.,
                bps_evidence_reliability=1., player_evidence_confidence=1.,
                player_name=f"Player {pid}", team_name=f"Team {team}", price=5.,
                ownership_percent=10., minutes_confidence=1., set_piece_role="NONE",
                assist_conversion_reliability=1.))
        goals=[dict(fixture_id=99, gameweek=38, home_team_id=1, away_team_id=2,
            model_lambda_home=1., model_lambda_home_nonpenalty=1., model_lambda_home_penalty=0.,
            model_lambda_away=1., model_lambda_away_nonpenalty=1., model_lambda_away_penalty=0.,
            model_confidence=1., forecast_timestamp="2026-12-09T12:00:00+00:00",
            is_pre_deadline_data=True)]
        history=pd.DataFrame([dict(player_code=pid,minutes_played=90.,recency_weight=1.)
                              for pid in (1,2)])
        arguments=dict(notebook=NOTEBOOK,features=features,team_goals=goals,
            team_probabilities=[dict(fixture_id=99,home_clean_sheet_probability=math.exp(-1),
                                      away_clean_sheet_probability=math.exp(-1))],
            role_history=history, rest_days={(1,1,99):7.,(2,2,99):7.},
            team_codes={1:1,2:2},assist_profiles={1:dict(assist_per_goal=.5,reliability=1.),
                2:dict(assist_per_goal=.5,reliability=1.)},league_assist_rate=.5,
            generated_at="2026-12-09T12:00:00+00:00",model_version="test")
        result=calculate_fixture_points(**arguments)
        self.assertEqual(set(result.player_id),{1,2})
        self.assertEqual(set(result.gameweek),{38})
        self.assertTrue(result.calculation_status.eq("READY").all())
        self.assertTrue(result.fixture_expected_points.map(math.isfinite).all())
        self.assertTrue(result.expected_goals.eq(1.).all())
        self.assertTrue(result.expected_assists.eq(.5).all())
        with self.assertRaisesRegex(ValueError,"Missing player model features"):
            calculate_fixture_points(**dict(arguments,features=features[:1]))

        # Real original scorer + Monte Carlo, without any archived predictions.
        # Two fixtures in GW37 and a third in GW38 exercise the remaining horizon.
        import numpy as np
        goals2=[dict(goals[0], fixture_id=fid, gameweek=gw)
                for fid,gw in ((97,37),(98,37),(99,38))]
        probs2=[dict(arguments["team_probabilities"][0], fixture_id=f["fixture_id"])
                for f in goals2]
        rest={(pid,pid,f["fixture_id"]):7. for pid in (1,2) for f in goals2}
        args=dict(arguments,team_goals=goals2,team_probabilities=probs2,rest_days=rest)
        fixtures, weeks=calculate_forecast(**args)
        self.assertEqual(len(fixtures),6)
        self.assertEqual(len(weeks),4)
        self.assertEqual(set(weeks.gameweek),{37,38})
        self.assertTrue(np.isfinite(fixtures.return_mc_mean).all())
        self.assertTrue(weeks.loc[weeks.gameweek==37,"fixture_count"].eq(2).all())
        for (pid,gw), part in fixtures.groupby(["player_id","gameweek"]):
            row=weeks.loc[(weeks.player_id==pid)&(weeks.gameweek==gw)].iloc[0]
            self.assertAlmostEqual(row.return_mc_mean, part.return_mc_mean.sum())
            self.assertAlmostEqual(row.analytical_xpts, part.fixture_expected_points.sum())
            if gw==38:
                self.assertEqual(row.return_p90, part.iloc[0].return_p90)
        again, again_weeks=calculate_forecast(**args)
        pd.testing.assert_frame_equal(fixtures,again)
        pd.testing.assert_frame_equal(weeks,again_weeks)
