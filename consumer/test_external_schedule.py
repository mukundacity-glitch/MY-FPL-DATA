import unittest
from datetime import datetime, timezone
from refresh_external_schedule import CLUBS, refresh


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        self.ids = {name: i for i, name in enumerate(CLUBS.values(), 1)}
        self.now = datetime(2026, 12, 26, tzinfo=timezone.utc)
        self.old = dict(matches=[], manager_rotation={'1': .8}, international_breaks=[dict(name='break')])
        self.game = dict(id='12', date='2027-01-08T13:00Z', status=dict(type=dict(name='STATUS_SCHEDULED')),
                         competitions=[dict(timeValid=True, competitors=[
                             dict(homeAway='home', team=dict(id='359', displayName='Arsenal')),
                             dict(homeAway='away', team=dict(id='382', displayName='Man City'))])])

    def refresh(self):
        return refresh(self.old, self.ids, self.now,
                       lambda slug, month: [self.game, self.game] if slug == 'eng.fa' else [])

    def test_both_sides_once_and_preserve_manual_inputs(self):
        data = self.refresh()
        self.assertEqual([r['venue'] for r in data['matches']], ['home', 'away'])
        self.assertEqual(data['international_breaks'], self.old['international_breaks'])
        self.assertEqual(data['manager_rotation'], self.old['manager_rotation'])
        self.old['matches'] = [dict(data['matches'][0], source='manual', opponent='manual override')]
        self.assertEqual(self.refresh()['matches'][0]['opponent'], 'manual override')
        self.assertEqual(len(self.refresh()['matches']), 2)

    def test_reject_missing_kickoff_and_postponement(self):
        self.game['competitions'][0]['timeValid'] = False
        with self.assertRaises(ValueError):
            self.refresh()
        self.game['competitions'][0]['timeValid'] = True
        self.game['status']['type']['name'] = 'STATUS_POSTPONED'
        with self.assertRaises(ValueError):
            self.refresh()

    def test_reject_missing_club(self):
        self.ids.pop('ARS')
        with self.assertRaises(ValueError):
            self.refresh()
