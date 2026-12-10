import unittest
from copy import deepcopy
from fpl_vortex_core.publishing.workbook_views import build, NAMES


def example():
    last=dict(played=5,wins=3,draws=1,losses=1,goals_for=6,goals_against=4,points=10,clean_sheets=2)
    club=dict(team_id=1,name="Team",views={"all":{"last_five":"W W D L W","last_five_summary":last}},
              next_five_gameweeks=[])
    p=dict(player_id=7,team_id=1,position="MID",actual_points_per_appearance=5,
           official_observations=dict(player_code=777,player="Test",price_gbp_m=5.2,ownership_pct=12,
               totals=dict(total_points=50,minutes=400),event_price_delta_gbp_m=.1,
               season_price_delta_gbp_m=.2,net_transfers_event=100,transfers_in_event=110,transfers_out_event=10),
           research_forecast_by_gameweek=[dict(gameweek=15,xpts=4.3,expected_minutes=67,
                fixture_count=1,coverage="complete")])
    return {"metadata":dict(schema_version="fpl-v3-player-context-v1",production_release_enabled=False,
                           season="2026-27",next_gameweek=15,settled_gameweeks=[14],generated_at="2026-12-09T14:00:00Z",
                           research_player_model="source",selected_v3={"status":"not_generated_here"}),
            "players":[p],"club_statistics":{"teams":[club]},"research_schedule":{"fixtures":[]}}


class WorkbookViews(unittest.TestCase):
    def test_all_tabs_and_source_separation(self):
        d=build(example())
        self.assertEqual(set(d["views"]),set(NAMES))
        self.assertFalse(d["metadata"]["google_sheet_written"])
        for x in ("Top 100 Template","Top 100 Transfers","Haul Potential"):
            self.assertEqual(d["views"][x]["status"],"blocked")
            self.assertEqual(d["views"][x]["rows"],[])
        p=d["views"]["Player xPts"]["rows"][0]
        self.assertEqual(p["xpts"],4.3)
        self.assertEqual(p["forecast_status"],"research_only")
        self.assertIsNone(p["haul_10_plus_pct"])
        self.assertEqual(d["views"]["Price Watch"]["rows"][0]["move"],"RISE")
        self.assertEqual(d["views"]["Transfer Picks"]["rows"][0]["position_rank"],1)
        self.assertEqual(d["views"]["Team Form - Last 5"]["rows"][0]["points"],10)

    def test_partial_projection_never_ranked(self):
        c=example()
        c["players"][0]["research_forecast_by_gameweek"][0]["coverage"]="partial"
        d=build(c)
        self.assertEqual(d["views"]["Player xPts"]["rows"],[])

    def test_duplicate_gameweek_fails(self):
        c=example();rows=c["players"][0]["research_forecast_by_gameweek"]
        rows.append(deepcopy(rows[0]))
        with self.assertRaisesRegex(ValueError,"duplicate"):
            build(c)
