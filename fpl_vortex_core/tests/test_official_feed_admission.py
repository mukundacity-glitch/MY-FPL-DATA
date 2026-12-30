"""Regression tests for ingestion checks shared by actual shadow entry points."""
from datetime import datetime, timedelta, timezone
import gzip
import json
from pathlib import Path
import unittest

from fpl_vortex_core.benchmark.player_cycle import player_cycle
from fpl_vortex_core.ingestion import official_team_feed as feed
from fpl_vortex_core.publishing.player_estimates_shadow import build_player_estimates

ROOT = Path(__file__).resolve().parents[2]
SOURCE = (ROOT / "historical_evidence/continuous_shadow/fdr/sources/"
          "958688dc939d35fc3a130a1c34d3b912c448b388c4eba4fd9ba7a11b1aad9f8f.json.gz")


class FeedAdmissionTests(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads(gzip.decompress(SOURCE.read_bytes()))
        self.observed = datetime.fromisoformat(self.doc["generated_at"])
        self.boot = self.doc["bootstrap"]
        self.fixtures = self.doc["fixtures"]

    def test_real_pinned_fpl_schedule_and_earliest_deadline(self):
        rounds, target = feed.coherent_schedule(self.boot, self.fixtures, observed=self.observed)
        self.assertEqual((len(rounds), target), (38, 15))
        self.boot["events"][14]["is_next"] = False
        with self.assertRaisesRegex(ValueError, "earliest future"):
            feed.coherent_schedule(self.boot, self.fixtures, observed=self.observed)
        self.boot["events"][15]["is_next"] = True
        with self.assertRaisesRegex(ValueError, "earliest future"):
            feed.coherent_schedule(self.boot, self.fixtures, observed=self.observed)

    def test_duplicate_deleted_and_incorrect_gameweek_fail(self):
        args = (self.boot,)
        kw = {"observed": self.observed}
        with self.assertRaisesRegex(ValueError, "fixture identifiers"):
            feed.coherent_schedule(*args, self.fixtures + self.fixtures[:1], **kw)
        with self.assertRaisesRegex(ValueError, "fixture coverage"):
            feed.coherent_schedule(*args, self.fixtures[1:], **kw)
        with self.assertRaisesRegex(ValueError, "pairing or gameweek"):
            feed.coherent_schedule(*args, [{**self.fixtures[0], "event": 39}, *self.fixtures[1:]], **kw)

    def test_reassignments_include_unassigned_blank_and_double(self):
        fixtures = [{**r, "event": None if r["event"] == 15 else 17 if r["event"] == 16 else r["event"]}
                    for r in self.fixtures]
        self.assertEqual(feed.coherent_schedule(self.boot, fixtures, observed=self.observed)[1], 15)

    def test_each_entrypoint_rejects_stale_and_future_sources_before_side_effects(self):
        wall = datetime.now(timezone.utc)
        def bad(source):
            return lambda route: (b"{}", wall, source)
        for source in (wall + timedelta(minutes=1), wall - timedelta(minutes=31)):
            with self.subTest(source=source):
                for entrypoint in (
                    lambda: feed.capture(load=bad(source)),
                    lambda: player_cycle(ROOT, "/does-not-exist", load=bad(source)),
                    lambda: build_player_estimates(ROOT, "/does-not-exist", load=bad(source)),
                ):
                    with self.assertRaisesRegex(ValueError, "Invalid or stale official FPL"):
                        entrypoint()

    def test_fresh_individually_but_mixed_source_times_fail(self):
        wall = datetime.now(timezone.utc)
        def load(route):
            effective = wall if route == "bootstrap-static/" else wall - timedelta(minutes=5)
            return b"{}", wall, effective
        with self.assertRaisesRegex(ValueError, "too far apart"):
            feed.coherent_pair(load)

    def test_reject_naive_observation(self):
        now = datetime.now(timezone.utc)
        with self.assertRaises(ValueError):
            feed.checked_response(lambda route: (b"{}", now.replace(tzinfo=None), now), "fixtures/")
