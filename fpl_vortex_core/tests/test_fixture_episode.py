import gzip
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from fpl_vortex_core.media.fixture_episode import scenes

ROOT = Path(__file__).resolve().parents[2]
LEDGER = ROOT / "historical_evidence/continuous_shadow/fdr"
KEY = "5075575abfc88ad20cebee92a516d1dc341a4b56ce824bdf60c19f37d9662772"


class EpisodeTests(unittest.TestCase):
    def test_real_edition_join_and_chronology(self):
        report, rows = scenes(LEDGER,KEY)
        self.assertEqual(report["start_gameweek"],15)
        self.assertEqual(len({r["fixture_id"] for r in rows}),10)
        self.assertEqual([r["kickoff"] for r in rows],sorted(r["kickoff"] for r in rows))
        self.assertTrue(all(r["away"]!=r["home"] and 0<=r["home_cs"]<=1 for r in rows))

    def test_modified_source_bytes_are_rejected(self):
        doc = json.loads(gzip.decompress((LEDGER/"forecasts"/(KEY+".json.gz")).read_bytes()))
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d/"forecasts").mkdir(); (d/"sources").mkdir()
            (d/"forecasts"/(KEY+".json.gz")).write_bytes((LEDGER/"forecasts"/(KEY+".json.gz")).read_bytes())
            (d/"sources"/(doc["archive_sha256"]+".json.gz")).write_bytes(gzip.compress(b"{}"))
            with self.assertRaisesRegex(ValueError,"Unverified source"):
                scenes(d,KEY)

    def test_incomplete_schedule_in_frozen_forecast_is_rejected(self):
        doc = json.loads(gzip.decompress((LEDGER/"forecasts"/(KEY+".json.gz")).read_bytes()))
        removed=doc["predictions"][0]["fixture_id"]
        doc["predictions"]=[r for r in doc["predictions"] if r["fixture_id"]!=removed]
        raw=json.dumps(doc).encode(); key=hashlib.sha256(raw).hexdigest()
        with TemporaryDirectory() as tmp:
            d=Path(tmp);(d/"forecasts").mkdir();(d/"sources").mkdir()
            (d/"forecasts"/(key+".json.gz")).write_bytes(gzip.compress(raw))
            source=doc["archive_sha256"]+".json.gz"
            (d/"sources"/source).write_bytes((LEDGER/"sources"/source).read_bytes())
            with self.assertRaisesRegex(ValueError,"Incomplete scheduled"):
                scenes(d,key)
