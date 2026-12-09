import unittest
from fpl_vortex_core.adapters.day1_wildcard_bridge import prepare


class Bridge(unittest.TestCase):
    def setUp(self):
        self.weeks=list(range(15,21));self.players=[dict(id=91,team=1,status="a")]
        self.fixtures=[dict(id=i,event=g,team_h=1,team_a=2) for i,g in enumerate([15,15,17,18,19,20],1)]
        self.date="2026-12-07T08:00:00Z"
        self.times=dict(cutoff=self.date,forecast_at=self.date,roster_at=self.date,deadline="2026-12-12T09:00:00Z")
        self.times["expected_fixture_ids"]={g:[f["id"] for f in self.fixtures if f["event"]==g] for g in self.weeks}
        self.rows=[dict(player_id=91,fixture_id=f["id"],gameweek=f["event"],team_id=1,opponent_team_id=2,
            is_pre_deadline_data=True,forecast_timestamp=self.date,model_version="v",calculation_status="READY",
            fixture_expected_points=4,start_probability=.8,expected_minutes=70) for f in self.fixtures]
    def run_bridge(self):
        return prepare(self.fixtures,self.rows,self.players,self.weeks,**self.times)
    def test_double_blank_blocked(self):
        self.rows[-1].update(calculation_status="BLOCKED",fixture_expected_points=None)
        m,w=self.run_bridge()
        self.assertEqual([r["gameweek_expected_points"] for r in w],[8,0,4,4,4,None])
        self.assertEqual(m[0]["expected_minutes"],70)
    def test_late_roster(self):
        self.times["roster_at"]="2026-12-08T08:00:00Z"
        with self.assertRaises(ValueError):self.run_bridge()
    def test_missing_fixture_is_not_a_blank(self):
        self.rows.pop()
        with self.assertRaises(ValueError):self.run_bridge()

    def test_incomplete_calendar_not_a_blank(self):
        self.fixtures.pop()
        self.rows.pop()
        with self.assertRaisesRegex(ValueError,"incomplete official fixture calendar"):self.run_bridge()

    def test_missing_late_week_fixture_or_projection_is_not_extrapolated(self):
        self.weeks.extend(range(21, 25))
        for gw in range(21, 25):
            self.fixtures.append(dict(self.fixtures[-1], event=gw, id=gw))
            self.rows.append(dict(self.rows[-1], gameweek=gw, fixture_id=gw))
            self.times["expected_fixture_ids"][gw] = [gw]
        self.assertEqual(len(self.run_bridge()[1]), 10)
        self.rows.pop()
        with self.assertRaisesRegex(ValueError, "missing player fixture"):
            self.run_bridge()
