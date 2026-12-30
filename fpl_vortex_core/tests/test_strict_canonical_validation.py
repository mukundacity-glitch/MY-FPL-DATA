"""Independent synthetic oracles against the actual canonical contract, not a stub schema."""
import copy
import unittest
from test_invariants import SCHEMA, sample
from fpl_vortex_core.contracts.validation import validate


class CanonicalCrossRowTests(unittest.TestCase):
    def test_orphan_and_duplicate_fixture(self):
        for broken in ("missing", "duplicate", "same_teams"):
            with self.subTest(broken=broken):
                s = sample()
                if broken == "missing":
                    s["fixtures"].clear()
                elif broken == "duplicate":
                    s["fixtures"].append(copy.deepcopy(s["fixtures"][0]))
                else:
                    s["fixtures"][0]["away_team_id"] = s["fixtures"][0]["home_team_id"]
                with self.assertRaisesRegex(ValueError, "fixture"):
                    validate(s, SCHEMA)

    def test_venue_team_opponent_and_gameweek_links(self):
        for table, field, value in [
            ("team_fixture_forecasts", "venue", "A"),
            ("team_fixture_forecasts", "opponent_id", 99),
            ("team_fixture_forecasts", "team_id", 99),
            ("player_fixture_forecasts", "team_id", 99),
            ("team_fixture_forecasts", "gameweek", 19),
            ("player_fixture_forecasts", "gameweek", 19),
        ]:
            with self.subTest(table=table,field=field):
                s = sample()
                s[table][0][field] = value
                with self.assertRaises(ValueError):
                    validate(s, SCHEMA)

    def test_both_home_and_away_are_legal(self):
        s = sample()
        s["team_fixture_forecasts"][0].update(venue="A", team_id=2, opponent_id=1)
        validate(s, SCHEMA)

    def test_duplicate_dgw_aggregate(self):
        s = sample()
        s["player_gameweek_forecasts"].append(copy.deepcopy(s["player_gameweek_forecasts"][0]))
        with self.assertRaisesRegex(ValueError,"Duplicate player gameweek"):
            validate(s, SCHEMA)

    def test_dgw_minutes_and_missing_component(self):
        for first, total in ((70,0), (None,70)):
            with self.subTest(first=first,total=total):
                s=sample()
                s["player_fixture_forecasts"][0]["expected_minutes"]=first
                s["player_gameweek_forecasts"][0]["expected_minutes"]=total
                with self.assertRaisesRegex(ValueError,"expected minutes"):
                    validate(s, SCHEMA)
        s["player_gameweek_forecasts"][0]["expected_minutes"]=None
        validate(s, SCHEMA)

    def test_null_component_does_not_become_zero_points(self):
        s=sample()
        s["player_fixture_forecasts"][0]["points"]=None
        s["player_gameweek_forecasts"][0]["points"]["mean"]=4
        with self.assertRaisesRegex(ValueError,"Cannot aggregate missing fixture"):
            validate(s, SCHEMA)
        s["player_gameweek_forecasts"][0]["points"]=None
        validate(s, SCHEMA)

    def test_quantiles_at_both_levels(self):
        for table in ("player_fixture_forecasts","player_gameweek_forecasts"):
            with self.subTest(table=table):
                s=sample()
                s[table][0]["points"].update(p10=10,p50=8,p90=6)
                with self.assertRaisesRegex(ValueError,"quantile ordering"):
                    validate(s, SCHEMA)

    def test_wdl_vector_is_wholly_absent_or_complete(self):
        s=sample()
        row=s["team_fixture_forecasts"][0]
        row.update(win_probability=None,draw_probability=.8,loss_probability=.7,
                   expected_league_points=None)
        with self.assertRaisesRegex(ValueError,"Partial WDL distribution"):
            validate(s, SCHEMA)
        row.update(draw_probability=None)
        with self.assertRaisesRegex(ValueError,"Partial WDL distribution"):
            validate(s, SCHEMA)
        row.update(loss_probability=None)
        validate(s, SCHEMA)

    def test_expected_league_points_is_three_for_a_win_one_for_a_draw(self):
        s=sample()
        row=s["team_fixture_forecasts"][0]
        row.update(win_probability=.4,draw_probability=.1,loss_probability=.5,
                   expected_league_points=1.3)
        validate(s, SCHEMA)
        row["expected_league_points"]=1.9
        with self.assertRaisesRegex(ValueError,"league points"):
            validate(s, SCHEMA)

    def test_unsupported_zero_is_not_blank(self):
        s=sample()
        s["player_fixture_forecasts"]=[]
        gw=s["player_gameweek_forecasts"][0]
        gw.update(fixture_ids=[],status="unavailable",expected_minutes=None,points=None)
        validate(s, SCHEMA)
        gw.update(expected_minutes=0)
        with self.assertRaisesRegex(ValueError,"without fixture evidence"):
            validate(s, SCHEMA)
        gw["status"]="blank"
        validate(s, SCHEMA)

    def test_blank_cannot_have_fixture_rows(self):
        s=sample()
        s["player_gameweek_forecasts"][0]["status"]="blank"
        with self.assertRaisesRegex(ValueError,"Blank gameweek"):
            validate(s, SCHEMA)
