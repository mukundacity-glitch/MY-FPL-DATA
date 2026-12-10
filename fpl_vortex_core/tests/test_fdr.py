import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from fpl_vortex_core.adapters.fdr import FdrResearchCandidate


class FdrAdapterTests(unittest.TestCase):
    def setUp(self):
        self.candidate = FdrResearchCandidate.__new__(FdrResearchCandidate)
        self.candidate.config = {"strength": {"completion_buffer_hours": 3}, "probability": {
            "attack_thresholds": [2, 1.65, 1.3, 1], "defence_thresholds": [.5, .38, .27, .17]}}
        self.candidate.temporal = SimpleNamespace(training_rows=lambda rows, cutoff, strict: rows,
            asof_rows=lambda rows, cutoff, keys, fields: rows)
        self.candidate.strength = SimpleNamespace(fit=lambda *args: SimpleNamespace(rates=lambda *_: (1.6, 1.1), rho=0))
        self.candidate.prob = SimpleNamespace(score_matrix=lambda *args: None,
            summary=lambda matrix: dict(home_xg=1.6, away_xg=1.1, home_cs=.35, away_cs=.2,
                home_win=.5, away_win=.25, draw=.25, home_expected_points=1.75, away_expected_points=1),
            band=lambda value, thresholds: next((i+1 for i, x in enumerate(thresholds) if value >= x), 5))
        self.evidence = dict(observed_at="2026-12-08T10:00:00Z", effective_at="2026-12-08T09:00:00Z",
            evidence_class="point_in_time", payload=dict(season="2026-27", fdr_team_ids=[1,2], fdr_target_gameweek=15,
                fdr_history=[dict(kickoff="2026-12-06T10:00:00Z")],
                fdr_fixtures=[dict(id=1,event=15,kickoff="2026-12-12T15:00:00Z",deadline="2026-12-12T10:00:00Z",home=1,away=2)]))

    def test_two_sides_coherent(self):
        a, b = self.candidate.predict(self.evidence)
        self.assertEqual(a["projected_goals"], b["projected_goals_against"])
        self.assertEqual(a["win_probability"], b["loss_probability"])
        self.assertEqual(a["overall_fdr"], (a["attack_fdr"]+a["defence_fdr"])/2)
        self.assertEqual(a["status"], "research_only")

    def test_reconstructed_evidence_blocked(self):
        self.evidence["evidence_class"] = "reconstructed"
        with self.assertRaisesRegex(ValueError, "Unverified"):
            self.candidate.predict(self.evidence)

    def test_incomplete_training_blocked(self):
        self.evidence["payload"]["fdr_history"][0]["kickoff"] = "2026-12-08T08:00:00Z"
        with self.assertRaisesRegex(ValueError, "No completed"):
            self.candidate.predict(self.evidence)

    def test_post_deadline_blocked(self):
        self.evidence["payload"]["fdr_fixtures"][0]["deadline"] = self.evidence["observed_at"]
        with self.assertRaisesRegex(ValueError, "post-deadline"):
            self.candidate.predict(self.evidence)

    def test_no_observed_schedule_blocked(self):
        self.evidence["payload"]["fdr_fixtures"] = []
        with self.assertRaisesRegex(ValueError, "No observed"):
            self.candidate.predict(self.evidence)

    def test_wrong_team_blocked(self):
        self.evidence["payload"]["fdr_fixtures"][0]["away"] = 3
        with self.assertRaisesRegex(ValueError, "Invalid"):
            self.candidate.predict(self.evidence)
