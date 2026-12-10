import copy
import unittest
from fpl_vortex_core.contracts.release_policy import admit_live_review

class LiveReviewTests(unittest.TestCase):
    def setUp(self):
        self.policy = dict(mode='production', production_release_enabled=True, live_review=dict(
            max_age_hours=12, allow_legacy_fallback=False, allow_seed_fallback=False,
            allow_mixed_snapshot_ids=False, current_source_max_age_hours={'official': 6}))
        self.snapshot = dict(season='2026-27', gameweek=16, snapshot_id='a'*64, forecast_mode='live_update',
            data_cutoff_timestamp='2026-12-10T09:00:00Z', generated_at='2026-12-10T09:15:00Z',
            target_deadline='2026-12-09T09:00:00Z', valid_until='2026-12-10T21:00:00Z',
            sources=[dict(source_id='official', evidence_class='point_in_time', sha256='b'*64,
                          observed_at='2026-12-10T09:00:00Z', effective_at='2026-12-10T08:00:00Z')],
            quality=dict(release_status='validated', observations_status='mixed', missing_sources=[]),
            fixtures=[dict(fixture_id=1, gameweek=16, status='settled'),
                      dict(fixture_id=2, gameweek=16, status='scheduled'),
                      dict(fixture_id=3, gameweek=16, status='started')],
            actual_fixtures=[dict(fixture_id=1, status='settled', observed_at='2026-12-10T08:00:00Z', home_goals=2, away_goals=1)],
            actual_player_fixtures=[])
    def admit(self):
        return admit_live_review(self.snapshot, now='2026-12-10T10:00:00Z', expected_season='2026-27',
                                 expected_gameweek=16, expected_fixture_ids=[1,2,3], policy=self.policy)
    def test_partial_review(self):
        result = self.admit()
        self.assertTrue(result['must_disclose_incomplete'])
        self.assertFalse(result['complete'])
        self.assertEqual(result['completed_fixture_ids'], [1])
        self.assertEqual(result['remaining_fixture_ids'], [2,3])
    def test_wrong_round(self):
        self.snapshot['gameweek'] = 15
        with self.assertRaisesRegex(ValueError, 'Wrong gameweek'): self.admit()
    def test_missing_fixture(self):
        self.snapshot['fixtures'].pop()
        with self.assertRaisesRegex(ValueError, 'coverage mismatch'): self.admit()
    def test_fake_finished_result(self):
        self.snapshot['actual_fixtures'].append(dict(self.snapshot['actual_fixtures'][0], fixture_id=2))
        with self.assertRaisesRegex(ValueError, 'status mismatch'): self.admit()
    def test_missing_result(self):
        self.snapshot['actual_fixtures'] = []
        with self.assertRaisesRegex(ValueError, 'Incomplete or premature'): self.admit()
    def test_future_result(self):
        self.snapshot['actual_fixtures'][0]['observed_at'] = '2026-12-10T10:00:00Z'
        with self.assertRaisesRegex(ValueError, 'observation time'): self.admit()
    def test_false_complete_label(self):
        self.snapshot['quality']['observations_status'] = 'settled'
        with self.assertRaisesRegex(ValueError, 'quality mismatch'): self.admit()
    def test_settled_review(self):
        for row in self.snapshot['fixtures'][1:]:
            row['status'] = 'settled'
            self.snapshot['actual_fixtures'].append(dict(self.snapshot['actual_fixtures'][0], fixture_id=row['fixture_id']))
        self.snapshot['quality']['observations_status'] = 'settled'
        self.assertTrue(self.admit()['complete'])
    def test_stale_review_source(self):
        self.snapshot['sources'][0]['effective_at'] = '2026-12-09T22:00:00Z'
        with self.assertRaisesRegex(ValueError, 'Stale current source'): self.admit()
    def test_disabled_by_default(self):
        self.policy['production_release_enabled'] = False
        with self.assertRaisesRegex(ValueError, 'Production release disabled'): self.admit()
    def test_not_forecast(self):
        self.snapshot['forecast_mode'] = 'pre_deadline'
        with self.assertRaisesRegex(ValueError, 'Not a live review'): self.admit()
    def test_unfinished_player_stats(self):
        self.snapshot['actual_player_fixtures'] = [dict(fixture_id=2, player_id=9, status='settled', observed_at='2026-12-10T08:00:00Z')]
        with self.assertRaisesRegex(ValueError, 'unfinished player'): self.admit()

if __name__ == '__main__': unittest.main()
