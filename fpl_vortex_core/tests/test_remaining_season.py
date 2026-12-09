from collections import defaultdict
from copy import deepcopy
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

from fpl_vortex_core.publishing import remaining_season as season
from test_player_statistics import sample


class RemainingSeason(unittest.TestCase):
    def test_schedule_reassign_changes_signature_and_coverage(self):
        boot, fx, _, now = sample()
        row = next(f for f in fx if f["id"] == 104)
        row.update(event=2, kickoff_time="2026-08-24T13:00:00Z")
        _, a, known, teams = season.schedule(boot, fx, now)
        self.assertIn(104, teams[1,2])
        self.assertIn(104,known)
        row.update(event=3,kickoff_time="2026-08-31T13:00:00Z")
        _, b, _, teams = season.schedule(boot, fx, now)
        self.assertNotEqual(season.digest(season.canonical(a)), season.digest(season.canonical(b)))
        self.assertNotIn(104,teams[1,2])
        self.assertIn(104,teams[1,3])
        row.update(event=None,kickoff_time=None)
        _, c, known, _ = season.schedule(boot, fx, now)
        self.assertNotIn(104,known)
        self.assertIn(104,{f["id"] for f in c["pending"]})

    def test_double_gameweek_and_missing_teams(self):
        f = dict(fixture_id=1, expected_minutes=38, xg=.24, xa=.17, xpts=2.126)
        p = dict(player_id=7, gameweek=38, expected_minutes=76, xpts=4.25, fixture_count=2,
                 fixtures=[f,dict(f,fixture_id=5)])
        teams=defaultdict(set,{(1,38):{1,5}})
        season.validate_players([p],{7:1},38,teams,[])
        self.assertAlmostEqual(p["xa"],.34)
        self.assertEqual(p["coverage"],"complete")
        p["fixtures"][1]["fixture_id"]=1
        with self.assertRaisesRegex(ValueError, "schedule"):
            season.validate_players([p],{7:1},38,teams,[])

    def test_blank_is_zero_but_unconfirmed_is_unknown(self):
        stub=dict(player_id=7, gameweek=38, expected_minutes=0, xpts=0, fixture_count=0, fixtures=[])
        p=deepcopy(stub)
        season.validate_players([p],{7:1},38,defaultdict(set),[])
        self.assertEqual((p["coverage"],p["xg"]),("blank",0))
        p=deepcopy(stub)
        season.validate_players([p],{7:1},38,defaultdict(set),[dict(id=2,event=38,team_h=1,team_a=3)])
        self.assertEqual((p["coverage"],p["xg"]),("pending",None))

    def test_no_missing_or_impossible_minutes(self):
        with self.assertRaisesRegex(ValueError,"incomplete"):
            season.validate_players([],{3:1},38,defaultdict(set),[])
        p = dict(player_id=3,gameweek=38,expected_minutes=91,xpts=3,fixture_count=1,
                 fixtures=[dict(fixture_id=1,xg=.1,xa=.1,xpts=3,expected_minutes=91)])
        with self.assertRaisesRegex(ValueError,"estimate"):
            season.validate_players([p],{3:1},38,defaultdict(set,{(1,38):{1}}),[])

    def test_missing_team_side_rejected(self):
        h=dict(team_id=1,opponent_id=2,fixture_id=3,venue="H",gameweek=15,win_probability=.5,
               draw_probability=.3,loss_probability=.2,cs_probability=.33,
               projected_goals=1.6,projected_goals_against=1.1)
        with self.assertRaisesRegex(ValueError,"Missing"):
            season.validate_teams([h],{3:dict(team_h=1,team_a=2,event=15)})

    def test_read_back_and_integrity(self):
        with TemporaryDirectory() as directory:
            path=Path(directory)
            source={"fixtures":[]}
            r=season.export(dict(schedule=source,metadata=dict(schedule_sha256=season.digest(
                season.canonical(source)))),path)
            self.assertEqual(r,season.verify(path))
            (path/"receipt.json").write_text("{}")
            with self.assertRaises((ValueError,KeyError)):
                season.verify(path)
