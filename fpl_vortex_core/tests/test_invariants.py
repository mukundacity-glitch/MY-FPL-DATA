"""Synthetic contract checks; not evidence of forecasting accuracy."""
import copy
import json
import unittest
from pathlib import Path
from fpl_vortex_core.contracts.validation import validate
from fpl_vortex_core.adapters.day2_case import _vx_case_score, _vx_percentile

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = json.loads((ROOT / "schemas/master_forecast.schema.json").read_text())

def sample():
    stamp = "2026-01-01T00:00:00Z"
    deadline = "2026-01-02T00:00:00Z"
    h = "a" * 64
    ver = dict(model_id="synthetic", version="0", code_revision="test", config_sha256=h, validation_report_sha256=None)
    s = dict(schema_version="1.0.0-draft", snapshot_id=h, season="2025-26", gameweek=20, forecast_mode="pre_deadline", data_cutoff_timestamp=stamp, generated_at=stamp, target_deadline=deadline, valid_until=deadline, model_version="test", rules_version="test", scenario_id="test", rng_seed=1, versions={k: ver for k in ("team", "player", "decision")}, sources=[dict(source_id="test", provider="synthetic", uri="test", observed_at=stamp, effective_at=stamp, sha256=h, evidence_class="point_in_time")], quality=dict(release_status="research_only", observations_status="unavailable", team_forecast_status="research_only", player_forecast_status="research_only", decision_status="blocked", missing_sources=[], warnings=[]))
    for k in ("fixtures", "actual_fixtures", "actual_player_fixtures", "team_fixture_forecasts", "player_fixture_forecasts", "player_gameweek_forecasts", "player_horizon_forecasts", "team_horizon_forecasts", "table_artifacts"):
        s[k] = []
    points = lambda n: dict(mean=n, p10=0, p50=n, p90=n+2, method="synthetic", simulation_draws=None)
    for i in (1, 2):
        s["fixtures"].append(dict(fixture_id=i, gameweek=20, kickoff_utc=deadline, home_team_id=1, away_team_id=i+1, status="scheduled"))
        s["team_fixture_forecasts"].append(dict(fixture_id=i, team_id=1, opponent_id=i+1, venue="H", gameweek=20, status="research_only", projected_goals=1.8, projected_goals_against=.9, cs_probability=.4, win_probability=.5, draw_probability=.3, loss_probability=.2, expected_league_points=1.8, attack_fdr=2, defence_fdr=3, overall_fdr=2.5, official_fdr=3, fdr_scale_version="test", market_weight=0, unavailable_reason=None))
        s["player_fixture_forecasts"].append(dict(fixture_id=i, player_id=1, team_id=1, gameweek=20, position="MID", status="research_only", expected_minutes=70, p_appearance=.95, p_start=.8, p_60_plus=.7, expected_goals=.3, expected_assists=.2, p_defcon_award=.15, expected_bonus=.5, points=points(4), points_pmf=None, unavailable_reason=None))
    s["player_gameweek_forecasts"] = [dict(player_id=1, gameweek=20, fixture_ids=[1,2], status="research_only", expected_minutes=140, points=points(8), unavailable_reason=None)]
    return s

class ContractTests(unittest.TestCase):
    def test_valid_double(self):
        self.assertEqual(validate(sample(), SCHEMA)["player_gameweek_forecasts"][0]["points"]["mean"], 8)
    def test_invariants(self):
        cases = [("team_fixture_forecasts", "win_probability", .9, "WDL mass"), ("team_fixture_forecasts", "overall_fdr", 3, "FDR mismatch"), ("player_fixture_forecasts", "p_60_plus", 1, "Minutes probability ordering"), ("sources", "observed_at", "2026-01-02T00:00:00Z", "Future source")]
        for table, field, value, message in cases:
            with self.subTest(field=field):
                s = sample()
                s[table][0][field] = value
                with self.assertRaisesRegex(ValueError, message):
                    validate(s, SCHEMA)
        s = sample()
        s["player_gameweek_forecasts"][0]["points"]["mean"] = 7
        with self.assertRaisesRegex(ValueError, "Gameweek expected points mismatch"):
            validate(s, SCHEMA)
    def test_duplicate(self):
        s = sample()
        s["player_fixture_forecasts"].append(copy.deepcopy(s["player_fixture_forecasts"][0]))
        with self.assertRaisesRegex(ValueError, "Duplicate forecast identity"):
            validate(s, SCHEMA)
    def test_day2_score(self):
        a = dict(minutes=80, fdr=2, projection=5, xgi=.7, role="starter", warning="")
        b = dict(minutes=50, fdr=4, projection=2, xgi=.2, role="bench", warning="rotation")
        self.assertAlmostEqual(_vx_case_score(a, [a,b]), .988)
        self.assertAlmostEqual(_vx_case_score(b, [a,b]), .024)
        self.assertEqual(_vx_percentile([None], None), .5)

if __name__ == "__main__":
    unittest.main()
