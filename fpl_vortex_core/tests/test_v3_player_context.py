import unittest
from copy import deepcopy
from datetime import datetime, timezone

from fpl_vortex_core.publishing.v3_player_context import compose, eo_cohort


def source():
    at=datetime.now(timezone.utc).isoformat()
    deadline="2026-12-12T13:30:00Z"
    stats={"metadata":dict(season="2026-27",next_gameweek=15,next_deadline_utc=deadline,
        generated_at=at,settled_gameweeks=list(range(1,15)),sources={
        "bootstrap-static/":{"sha256":"boot"},"fixtures/":{"sha256":"fix"}},player_count=1,
        unavailable_fields={"shots":"unverified"}),
           "players":[dict(player_id=7,team_id=1,position="MID",ownership_pct=23.4,
                           totals=dict(appearances=2,total_points=11,shots=None))]}
    research={"metadata":dict(season="2026-27",start_gameweek=15,last_gameweek=16,
               target_deadline=deadline,settled_gameweeks=list(range(1,15)),
               official_bootstrap_sha256="boot",official_fixtures_sha256="fix",
               player_model="website",team_model="fdr",schedule_sha256="sched",
               scope="private_research",production_release_enabled=False),
               "player_gameweek_forecasts":[dict(player_id=7,team_id=1,gameweek=gw,xpts=5)
                                            for gw in (15,16)],"team_fixture_forecasts":[],
               "schedule":{}}
    return stats,research


class V3Context(unittest.TestCase):
    def test_observation_and_model_separation(self):
        result=compose(*source())
        row=result["players"][0]
        self.assertEqual(row["actual_points_per_appearance"],5.5)
        self.assertEqual(row["official_ownership_pct"],23.4)
        self.assertEqual(row["research_forecast_by_gameweek"][0]["xpts"],5)
        self.assertIsNone(row["selected_v3_forecast"])
        self.assertIsNone(row["effective_ownership_pct"])
        self.assertIsNone(row["official_observations"]["totals"]["shots"])
        self.assertFalse(result["metadata"]["production_release_enabled"])

    def test_reject_forecast_from_other_capture(self):
        stats,research=source()
        research["metadata"]["official_fixtures_sha256"]="other"
        with self.assertRaisesRegex(ValueError,"same official capture"):
            compose(stats,research)

    def test_reject_wrong_player_club_or_missing_week(self):
        for mode in ("club","missing","duplicate"):
            stats,research=source()
            rows=research["player_gameweek_forecasts"]
            if mode=="club": rows[0]["team_id"]=3
            if mode=="missing": rows.pop()
            if mode=="duplicate": rows.append(deepcopy(rows[0]))
            with self.assertRaises(ValueError):
                compose(stats,research)

    def test_selected_admission_stays_blocked(self):
        a=dict(season="2026-27",gameweek=15,status="blocked",reason_codes=["roster_changed"],
               sources={"bootstrap-static":{"sha256":"boot"},"fixtures":{"sha256":"fix"}})
        result=compose(*source(),selected_admission=a)
        self.assertEqual(result["metadata"]["selected_v3"]["admission_status"],"blocked")
        self.assertIsNone(result["players"][0]["selected_v3_forecast"])

    def test_eo_keeps_above_100_and_never_labels_sample_as_global(self):
        rows=[dict(player_id=i, selected_count=1, scoring_count=int(i==7),
                   scoring_multiplier_sum=2*int(i==7),ownership_percent=100,
                   scoring_lineup_percent=100*int(i==7),effective_ownership_percent=200*int(i==7))
              for i in range(1,16)]
        observed="2026-12-08T15:00:00Z"
        agg=dict(season="2026-27",gameweek=14,sample_size=1,observed_at=observed,cohort="test",
                 schema_version="fpl_observed_cohort_eo_v1",scope="settled_cohort_only",
                 production_release_enabled=False,players=rows)
        ctx=compose(*source(),cohort=agg)
        self.assertEqual(ctx["players"][0]["settled_sample_eo_pct"],200)
        self.assertIsNone(ctx["players"][0]["effective_ownership_pct"])
        self.assertFalse(ctx["metadata"]["eo_sample"]["global_or_projected"])
        with self.assertRaises(ValueError):
            eo_cohort(dict(agg,gameweek=15),season="2026-27",settled=[14])
        rows[6]["effective_ownership_percent"]=100
        with self.assertRaisesRegex(ValueError,"reconcile"):
            eo_cohort(agg,season="2026-27",settled=[14])
