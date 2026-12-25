import base64
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

try:
    from . import pull as p
except ImportError:
    import pull as p

SHA = "0" * 40
NOW = datetime(2026, 12, 9, 15, tzinfo=timezone.utc)
SCOPE = p.CATALOG["snapshots"]

def envelope(name, raw):
    return {"type":"file","path":name,"encoding":"base64","size":len(raw),
            "sha":hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest(),
            "content":base64.b64encode(raw).decode()}

def fake_get(files, calls):
    def get(url):
        calls.append(url)
        if url.startswith("/branches/"):
            return {"commit":{"sha":SHA}}
        path, sep, ref = url.removeprefix("/contents/").partition("?ref=")
        if sep == "" or ref != SHA:
            raise AssertionError("File not pinned to the resolved commit")
        return envelope(path,files[path])
    return get

def fixture():
    m={"schema_version":1,"season":"2026-27","generated_at":"2026-12-09T14:00:00+00:00","next_gameweek":15}
    raw=json.dumps({"metadata":m,"players":[{"player_id":1}]}).encode()
    blob=gzip.compress(raw)
    rc={**m,"gzip_sha256":hashlib.sha256(blob).hexdigest(),"bundle_sha256":hashlib.sha256(raw).hexdigest()}
    entry=SCOPE["products"]["players"]
    return {entry["file"]:blob,entry["receipt"]:json.dumps(rc).encode()}

class Contract(unittest.TestCase):
    def test_pin_payload_and_receipt_to_same_commit(self):
        files=fixture()
        with tempfile.TemporaryDirectory() as dir:
            dst=Path(dir)/"snap"
            calls=[]
            lock=p.pull(fake_get(files,calls),["players"],dst,"2026-27",15,now=NOW)
            self.assertEqual(len([c for c in calls if c.startswith("/branches/")]),1)
            self.assertEqual(lock["commit"],SHA)
            self.assertEqual(set(lock["sha256"]),set(files))
            self.assertEqual(json.loads((dst/"snapshot-lock.json").read_text()),lock)
            for name, data in files.items():
                self.assertEqual((dst/name).read_bytes(),data)
            with self.assertRaisesRegex(ValueError,"never overwritten"):
                p.pull(fake_get(files,[]),["players"],dst,"2026-27",15,now=NOW)

    def test_wrong_season_gw_or_stale_submits_nothing(self):
        with tempfile.TemporaryDirectory() as dir:
            for season,gw,when,err in [
                ("2025-26",15,NOW,"Wrong season"),
                ("2026-27",14,NOW,"requested gameweek"),
                ("2026-27",15,NOW.replace(day=11),"Stale")]:
                dst=Path(dir)/"snap"
                if err == "Stale":
                    lock=p.pull(fake_get(fixture(),[]),["players"],dst,season,gw,now=when)
                    self.assertTrue(dst.exists())
                    self.assertTrue(lock["products"]["players"]["freshness"]["retained"])
                    dst_strict=Path(dir)/"strict"
                    with self.assertRaisesRegex(ValueError,"Stale"):
                        p.pull(fake_get(fixture(),[]),["players"],dst_strict,season,gw,now=when,
                               allow_retain=False)
                    self.assertFalse(dst_strict.exists())
                    continue
                with self.assertRaisesRegex(ValueError,err):
                    p.pull(fake_get(fixture(),[]),["players"],dst,season,gw,now=when)
                self.assertFalse(dst.exists())

    def test_cannot_use_research_accidentally(self):
        with tempfile.TemporaryDirectory() as dir:
            with self.assertRaisesRegex(ValueError,"--allow-research"):
                p.pull(fake_get({},[]),["fixtures_research"],Path(dir)/"bad","2026-27",15,now=NOW)

    def test_checksum_and_receipt_mismatch_reject(self):
        files=fixture()
        key=SCOPE["products"]["players"]["receipt"]
        bad=json.loads(files[key]); bad["gzip_sha256"]="0"*64
        files[key]=json.dumps(bad).encode()
        with tempfile.TemporaryDirectory() as dir:
            dst=Path(dir)/"snap"
            with self.assertRaisesRegex(ValueError,"Receipt hashes"):
                p.pull(fake_get(files,[]),["players"],dst,"2026-27",15,now=NOW)
            self.assertFalse(dst.exists())
            def bad_api(_):
                row=envelope(key,files[key]); row["sha"]="f"*40; return row
            with self.assertRaisesRegex(ValueError,"Git blob identity"):
                p.file_at(bad_api,SHA,key)

if __name__ == "__main__":
    unittest.main()
