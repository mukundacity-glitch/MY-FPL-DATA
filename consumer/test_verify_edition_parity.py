import gzip
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from verify_edition_parity import verify_parity

class EditionParityTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.a=Path(self.tmp.name)/"a"; self.b=Path(self.tmp.name)/"b"
        self.a.mkdir();self.b.mkdir()
        self.doc={"tables":{"player_gameweek":[{"player_id":1,"analytical_xpts":5.0}]},"metadata":{"season":"2026-27"},"roster":[{"player_id":1}],"scenarios":{"status":"ready"}}
    def write(self,path,doc,gz=False,run="1"):
        raw=json.dumps(doc,sort_keys=True).encode()
        dest=path/("current-predictions.json.gz" if gz else "current-predictions.json")
        dest.write_bytes(gzip.compress(raw) if gz else raw)
        (path/"receipt.json").write_text(json.dumps({"forecast_sha256":hashlib.sha256(raw).hexdigest(),"run_id":run}))
    def test_decisions_and_planning_history_are_only_permitted_difference(self):
        self.write(self.a,{**self.doc,"decisions":{},"planning_history":{}},True)
        self.write(self.b,{**self.doc,"decisions":{"plans":[1]}})
        self.assertEqual(verify_parity(self.a,self.b),"1")
    def test_detects_real_second_pass_xpts_drift(self):
        self.write(self.a,self.doc,True)
        self.write(self.b,{**self.doc,"tables":{"player_gameweek":[{"player_id":1,"analytical_xpts":5.01}]}})
        with self.assertRaisesRegex(ValueError,"frozen forecast changed: tables"):
            verify_parity(self.a,self.b)
    def test_detects_provenance_and_checksum(self):
        self.write(self.a,self.doc,True);self.write(self.b,self.doc,run="2")
        with self.assertRaisesRegex(ValueError,"provenance differs"):verify_parity(self.a,self.b)
        (self.b/"current-predictions.json").write_text("{}")
        with self.assertRaisesRegex(ValueError,"checksum"):verify_parity(self.a,self.b)
