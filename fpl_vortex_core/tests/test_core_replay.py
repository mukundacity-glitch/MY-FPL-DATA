import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from fpl_vortex_core.benchmark.core_replay import eligible_training, load_csv, replay, snapshot_rows
from fpl_vortex_core.ingestion.point_in_time import instant

ROOT = Path(__file__).resolve().parents[2]


class CoreReplayTests(TestCase):
    def test_training_uses_availability_not_event_date_and_enforces_buffer(self):
        before = instant("2026-12-05T11:00:00Z")
        a = dict(kickoff="2026-12-01T17:00:00Z", available_at_utc="2026-12-01T22:00:00Z")
        b = dict(a, available_at_utc="2026-12-05T11:00:01Z")
        c = dict(a, kickoff="2026-12-05T08:00:00Z")
        self.assertEqual(eligible_training([a, b, c], before, completion_hours=3), [a])

    def test_schedule_with_results_cannot_enter_the_model(self):
        row = dict(tournament="prem", gameweek="5", fotmob_id="5", home_team="11",
                   away_team="13", kickoff_time="2026-09-18T19:00:00",
                   finished="False", home_score="0", away_score="0",
                   home_expected_goals_xg="", away_expected_goals_xg="")
        with self.assertRaisesRegex(ValueError, "realised information"):
            snapshot_rows([row], gameweek=5, observed=instant("2026-09-18T09:00:00Z"),
                          codes={11: 1, 13: 2})

    def test_modified_input_rejected(self):
        raw = b"gameweek,finished\n1,False\n"
        git_hash = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
        manifest = {"files": {"pre-1": {"git_blob_sha": git_hash, "committed_at": "2026-08-20T12:00:00Z"}}}
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "pre-1.csv"
            path.write_bytes(raw)
            self.assertEqual(load_csv(Path(tmp), "pre-1", manifest)[1][0]["finished"], "False")
            path.write_bytes(raw.replace(b"False", b"True"))
            with self.assertRaisesRegex(ValueError, "Wrong historical Git blob"):
                load_csv(Path(tmp), "pre-1", manifest)

    @skipUnless(os.environ.get("FPL_CORE_REPLAY_SOURCES"), "external pinned CSVs not installed")
    def test_actual_replay_reproducible_and_locked_to_research(self):
        source = Path(os.environ["FPL_CORE_REPLAY_SOURCES"])
        folder = ROOT / "historical_evidence/core_replay"
        report = replay(ROOT, source, ROOT / "independent_data/archive/latest.json.gz",
                        json.loads((folder / "source_manifest.json").read_bytes()))
        expected = json.loads((folder / "team_results.json").read_bytes())
        self.assertEqual(report["scored_gameweeks"], 11)
        self.assertEqual(report["scored_fixtures"], 109)
        self.assertEqual(report["folds"], expected["folds"])
        for name in ("raw_fdr", "venue_mean"):
            for metric in expected["metrics"][name]:
                self.assertAlmostEqual(report["metrics"][name][metric], expected["metrics"][name][metric], places=7)
        self.assertFalse(report["promotion_allowed"])
