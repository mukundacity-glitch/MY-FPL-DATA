"""Website compatibility: explicit minutes scenarios remain in Vortex Math.

Supply the exact frozen V6 validation edition (no network or production action).
"""
import os
from datetime import datetime
from pathlib import Path
import unittest
from vortex_math import metrics


ROOT = Path(os.environ.get('VORTEX_VALIDATION_ROOT', Path(__file__).resolve().parents[2]))
ARGS = dict(
    archive_path=ROOT/'independent_data/archive/latest.json.gz',
    team_path=ROOT/'exports/metrics_current/current-predictions.json.gz',
    archive_sha256='7d3a8082a5c36184d95fef8acd18a7da857ffd0e819565fa1fd615408f34a129',
    forecast_sha256='986586e3bdc2e53d83fa9451ef5e78fac065ee816f487d48d5431bbb762d2ada',
    season='2026-27', gameweek=16,
    now=datetime.fromisoformat('2026-12-18T15:55:00Z'),
)


class WebsiteManualScenarioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank = metrics.open_bank(**ARGS)

    def test_default_unchanged_and_explicit_zero(self):
        before = self.bank.player(1, 16)
        scenario = self.bank.player(1, 16, minutes_override=0)
        self.assertEqual(scenario['scenario'], 'manual_minutes')
        self.assertEqual(scenario['xmins'], 0)
        self.assertEqual(scenario['xpts'], 0)
        self.assertTrue(all(x['minutes_confidence']=='manual' for x in scenario['fixtures']))
        self.assertEqual(self.bank.player(1, 16), before)
        self.assertNotIn('scenario', before)

    def test_manual_reuses_exact_canonical_fixture_math(self):
        p = self.bank.player(1, 16, minutes_override=90)
        self.assertEqual(p['xmins'], 90*len(p['fixtures']))
        self.assertEqual(p['xpts'], sum(f['xpts'] for f in p['fixtures']))
        self.assertEqual(self.bank.horizon(1, 1, minutes_override=90)['xpts'], p['xpts'])
        rounded = self.bank.player(1, 16, minutes_override=60.6)
        self.assertEqual(rounded['scenario_minutes_per_fixture'], 61)
        self.assertEqual(rounded['xmins'], 61*len(rounded['fixtures']))

    def test_invalid_manual_input_is_not_silently_clamped(self):
        for value in (-1, 91, True, '60', float('nan'), float('inf')):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.bank.player(1, 16, minutes_override=value)

    def test_blank_double_and_pending(self):
        key = (self.bank._players[1]['team'], 16)
        original = self.bank._teams[key]
        try:
            self.bank._teams[key] = []
            blank = self.bank.player(1, 16, minutes_override=90)
            self.assertEqual((blank['coverage'],blank['xpts'],blank['xmins']), ('blank',0,0))
            self.bank._teams[key] = [original[0],dict(original[0], fixture_id=99999)]
            double = self.bank.player(1, 16, minutes_override=90)
            self.assertEqual(double['xmins'],180)
            self.assertEqual(double['xpts'],2*double['fixtures'][0]['xpts'])
            self.bank._pending.add(key)
            pending = self.bank.player(1, 16, minutes_override=90)
            self.assertEqual(pending['coverage'],'pending')
            self.assertIsNone(pending['xmins'])
            self.assertIsNone(pending['xpts'])
        finally:
            self.bank._teams[key]=original
            self.bank._pending.discard(key)


if __name__ == '__main__':
    unittest.main()
