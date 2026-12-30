from datetime import datetime, timezone
from hashlib import sha256
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import unittest

from edition_pair import provider_ref, verify_pair


class EditionPairTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.a = self.root / "independent_data/archive"
        self.f = self.root / "exports/metrics_current"
        self.a.mkdir(parents=True)
        self.f.mkdir(parents=True)
        self.now = datetime(2026,12,18,16,tzinfo=timezone.utc)
        self.forecast = b""
        self.receipt = dict(provider_commit="a"*40, engine_commit="b"*40,
            run_id="42",run_attempt="1",forecast_sha256=sha256(self.forecast).hexdigest(),
            start_gameweek=16,calculated_at="2026-12-18T15:50:00+00:00",
            target_deadline="2026-12-19T11:00:00Z",season="2026-27",
            scope="verified_live_draft_no_consumer_activation")
        self.doc = dict(source_commit="a"*40,next_gameweek=16,through_gameweek=15,
            model_receipt=dict(provider_commit="a"*40,commit="b"*40,run_id="42",
                run_attempt="1",sha256="c"*64,scope=self.receipt["scope"]),
            model=dict(computedAt=self.receipt["calculated_at"],targetGw=16,
                deadlineAt=self.receipt["target_deadline"],season="2026/27",
                snapshot={"players":[dict(id=1,code=10,teamId=2)]},
                predictions=[dict(playerId=1,gameweeks=[dict(gw=16,points=5.0,expectedMinutes=85.0)])]))
        self.status = dict(complete=True,source_commit="a"*40,
            next_gameweek=16,through_gameweek=15,model_computed_at=self.receipt["calculated_at"])
        self.forecast = json.dumps(dict(metadata={k:self.receipt[k] for k in
            ("provider_commit","season","start_gameweek","calculated_at","target_deadline")},
            roster=[dict(player_id=1,player_code=10,team_id=2)],
            tables={"player_gameweek":[dict(gameweek=16,player_id=1,coverage="complete",analytical_xpts=5.0,expected_minutes=85.0)]})).encode()
        self.receipt["forecast_sha256"]=sha256(self.forecast).hexdigest()
        self.write()

    def write(self):
        raw=gzip.compress(json.dumps(self.doc).encode(),mtime=0)
        (self.a/"latest.json.gz").write_bytes(raw)
        self.status["sha256"]=sha256(raw).hexdigest()
        (self.a/"status.json").write_text(json.dumps(self.status))
        (self.f/"receipt.json").write_text(json.dumps(self.receipt))
        (self.f/"current-predictions.json.gz").write_bytes(gzip.compress(self.forecast,mtime=0))

    def test_exact_provider_pinned_not_moving_main(self):
        self.assertEqual(provider_ref(self.doc["model_receipt"]),"a"*40)
        for bad in ("main", "a"*39, "../path", None):
            with self.assertRaisesRegex(ValueError,"invalid forecast provider"):
                provider_ref({"provider_commit":bad})

    def test_matching_edition(self):
        self.assertEqual(verify_pair(self.root,now=self.now)["run_id"],"42")

    def test_actual_regression_moving_provider(self):
        self.status["source_commit"]=self.doc["source_commit"]="c"*40
        self.write()
        with self.assertRaisesRegex(ValueError,"provider commits differ"):
            verify_pair(self.root,now=self.now)

    def test_forecast_changed_between_archive_and_push(self):
        self.receipt["run_id"]="43";self.write()
        with self.assertRaisesRegex(ValueError,"runs differ"):
            verify_pair(self.root,now=self.now)

    def test_current_edition_hash_and_age(self):
        valid = self.forecast
        self.forecast=b'corrupt';self.write()
        with self.assertRaisesRegex(ValueError,"forecast checksum"):
            verify_pair(self.root,now=self.now)
        self.forecast = valid
        self.write()
        retained = verify_pair(self.root,now=datetime(2026,12,19,5,tzinfo=timezone.utc))
        self.assertEqual(retained["status"], "partial")
        self.assertTrue(retained["freshness"]["retained"])

    def test_same_run_different_payload_detected(self):
        self.doc["model"]["predictions"][0]["gameweeks"][0]["points"]=99.
        self.write()
        with self.assertRaisesRegex(ValueError,"shared player projections differ"):
            verify_pair(self.root,now=self.now)

    def test_real_verified_input_pair(self):
        fixture=os.environ.get("VORTEX_PAIR_FIXTURE")
        if not fixture:
            self.skipTest("No pinned real fixture supplied")
        captured=datetime(2026,12,18,15,55,tzinfo=timezone.utc)
        self.assertEqual(verify_pair(fixture,now=captured)["gameweek"],16)
