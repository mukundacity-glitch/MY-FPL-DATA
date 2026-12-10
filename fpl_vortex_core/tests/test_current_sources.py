from datetime import datetime, timezone
import unittest
from fpl_vortex_core.contracts.release_policy import admit_forecast

class CurrentSourceTests(unittest.TestCase):
    def setUp(self):
        self.policy = dict(mode='production', production_release_enabled=True, forecast=dict(
            max_age_hours=12, allow_legacy_fallback=False, allow_seed_fallback=False,
            allow_mixed_snapshot_ids=False, current_source_max_age_hours={'official': 6}))
        self.source = dict(source_id='official', evidence_class='point_in_time', sha256='b'*64,
                           observed_at='2026-12-10T09:00:00Z', effective_at='2026-12-10T08:00:00Z')
        self.snapshot = dict(season='2026-27', gameweek=16, snapshot_id='a'*64, forecast_mode='pre_deadline',
            data_cutoff_timestamp='2026-12-10T09:00:00Z', generated_at='2026-12-10T09:15:00Z',
            target_deadline='2026-12-12T09:00:00Z', valid_until='2026-12-10T21:00:00Z', sources=[self.source],
            quality=dict(release_status='validated', team_forecast_status='validated',
                player_forecast_status='validated', decision_status='validated', missing_sources=[]))
    def admit(self):
        return admit_forecast(self.snapshot, now='2026-12-10T10:00:00Z', expected_season='2026-27',
                              expected_gameweek=16, policy=self.policy)
    def test_valid(self):
        self.assertEqual(self.admit(), 'a'*64)
    def test_fresh_wrapper_stale_model(self):
        self.source['effective_at'] = '2026-12-09T23:00:00Z'
        with self.assertRaisesRegex(ValueError, 'Stale current source'): self.admit()
    def test_future_source(self):
        self.source['observed_at'] = '2026-12-10T09:30:00Z'
        with self.assertRaisesRegex(ValueError, 'chronology'): self.admit()
    def test_reconstructed(self):
        self.source['evidence_class'] = 'reconstructed'
        with self.assertRaisesRegex(ValueError, 'Unverified'): self.admit()
    def test_missing_source(self):
        self.snapshot['sources'] = []
        with self.assertRaisesRegex(ValueError, 'Missing current source'): self.admit()
    def test_duplicate(self):
        self.snapshot['sources'].append(dict(self.source))
        with self.assertRaisesRegex(ValueError, 'Duplicate'): self.admit()
    def test_empty_policy(self):
        self.policy['forecast']['current_source_max_age_hours'] = {}
        with self.assertRaisesRegex(ValueError, 'not configured'): self.admit()
    def test_history_not_current(self):
        self.snapshot['sources'].append(dict(source_id='training', evidence_class='reconstructed',
            sha256='c'*64, observed_at='2025-01-01T00:00:00Z', effective_at='2025-01-01T00:00:00Z'))
        self.assertEqual(self.admit(), 'a'*64)
    def test_invalid_age(self):
        self.policy['forecast']['current_source_max_age_hours']['official'] = 24
        with self.assertRaisesRegex(ValueError, 'Invalid source freshness'): self.admit()
    def test_invalid_digest(self):
        self.source['sha256'] = 'wrong'
        with self.assertRaisesRegex(ValueError, 'Invalid source digest'): self.admit()

if __name__ == '__main__': unittest.main()
