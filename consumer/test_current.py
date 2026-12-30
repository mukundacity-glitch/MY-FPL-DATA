import io
import json
from datetime import timedelta
from pathlib import Path
import tempfile
import unittest
import zipfile

try:
    from .current import fetch_current, safe_extract, verify_metrics
    from .metric_exports import write_views, FIXTURE
    from .verify_forecast import stamp
    from . import test_verify_forecast as fixture
except ImportError:
    from current import fetch_current, safe_extract, verify_metrics
    from metric_exports import write_views, FIXTURE
    from verify_forecast import stamp
    import test_verify_forecast as fixture

class CurrentTests(unittest.TestCase):
    def test_known_forecast_sidecars(self):
        raw = io.BytesIO()
        with zipfile.ZipFile(raw, 'w') as archive:
            archive.writestr('scenarios.json', '{}')
            archive.writestr('validated_snapshot.json', '{}')
        with tempfile.TemporaryDirectory() as directory:
            safe_extract(raw.getvalue(), Path(directory))
            self.assertTrue((Path(directory) / 'scenarios.json').is_file())
        raw = io.BytesIO()
        with zipfile.ZipFile(raw, 'w') as archive:
            archive.writestr('../scenarios.json', '{}')
        with tempfile.TemporaryDirectory() as directory, self.assertRaises(ValueError):
            safe_extract(raw.getvalue(), Path(directory))

    def setUp(self):
        self.case=fixture.ForecastEditionTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.root=self.case.root
        self.case.doc["tables"]["player_gameweek"][0].update(
            expected_goals=.4,expected_assists=.2,start_any_probability=.9,expected_minutes=70)
        self.case.doc["tables"]["player_fixture"][0].update({field:.6 for field,_ in FIXTURE.values()})
        self.case.doc["tables"]["player_fixture"][0].update(
            appearance_probability=.9, start_probability=.8, sixty_minute_probability=.6, expected_minutes=70)
        for r in self.case.doc["roster"]:
            r["ownership_percent"]=4.2
        self.case.doc["decisions"]["picks"]=[{}]
        self.case.write()
        self.receipt=json.loads((self.root/"receipt.json").read_bytes())
        self.receipt.update(engine_commit="a"*40,run_id="1",run_attempt="1")
        (self.root/"receipt.json").write_text(json.dumps(self.receipt))
        write_views(self.root,now=self.case.now)
        self.run=dict(id=1,head_sha="a"*40,run_attempt=1,
            head_branch="main",conclusion="success",status="completed",
            path=".github/workflows/live-math-forecast.yml")
        self.artifact=dict(id=2,name="vortex-forecast-edition",expired=False)

    def archive(self):
        out=io.BytesIO()
        with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as z:
            for p in self.root.rglob("*"):
                if p.is_file():
                    z.write(p,p.relative_to(self.root).as_posix())
        return out.getvalue()

    def download(self,output,target=None,**options):
        def get(path,token):
            self.assertEqual(token,"read-only")
            return {"workflow_runs":[self.run]} if "/workflows/" in path else {"artifacts":[self.artifact]}
        raw=self.archive()
        return fetch_current(output,token="read-only",now=self.case.now,get_json=get,
           download=lambda _id,_token:raw,
           target=target or (lambda _now:(self.receipt["season"],self.receipt["start_gameweek"],
                self.case.now+timedelta(hours=2))), **options)

    def test_current_verified_edition(self):
        output=self.root/"downloaded"
        target=lambda _now:(self.receipt["season"],self.receipt["start_gameweek"],
                           stamp(self.receipt["target_deadline"]))
        r=self.download(output,target)
        self.assertEqual(r["forecast_sha256"],self.receipt["forecast_sha256"])
        self.assertTrue((output/"metrics/xpts.json").is_file())

    def test_strict_reader_accepts_only_current_official_target(self):
        output=self.root/"downloaded"
        target=lambda _now:(self.receipt["season"],self.receipt["start_gameweek"],
                           stamp(self.receipt["target_deadline"]))
        receipt=self.download(output,target,require_fresh=True)
        self.assertTrue(receipt["freshness"]["current"])
        self.assertFalse(receipt["freshness"]["retained"])

    def test_strict_reader_rejects_wrong_gameweek_or_deadline(self):
        for gw,deadline in ((37,stamp(self.receipt["target_deadline"])),
                            (38,stamp(self.receipt["target_deadline"])+timedelta(hours=1))):
            output=self.root/"downloaded"
            target=lambda _now:(self.receipt["season"],gw,deadline)
            with self.subTest(gw=gw,deadline=deadline):
                with self.assertRaisesRegex(ValueError,"official target"):
                    self.download(output,target,require_fresh=True)
                self.assertFalse(output.exists())

    def test_strict_reader_rechecks_official_target_after_download(self):
        output=self.root/"downloaded"
        deadline=stamp(self.receipt["target_deadline"])
        targets=iter([(self.receipt["season"],38,deadline),
                      (self.receipt["season"],38,deadline+timedelta(hours=1))])
        with self.assertRaisesRegex(ValueError,"official target"):
            self.download(output,lambda _:next(targets),require_fresh=True)
        self.assertFalse(output.exists())

    def test_strict_reader_rejects_stale_edition_before_deadline(self):
        from datetime import datetime
        from unittest.mock import patch
        deadline=stamp(self.receipt["target_deadline"])
        late=self.case.now+timedelta(hours=13)
        raw=self.archive()
        output=self.root/"downloaded"
        def get(path,token):
            return {"workflow_runs":[self.run]} if "/workflows/" in path else {"artifacts":[self.artifact]}
        with patch("current.datetime",wraps=datetime) as clock:
            clock.now.side_effect=[late,late,late]
            with self.assertRaisesRegex(ValueError,"Stale"):
                fetch_current(output,token="read-only",get_json=get,download=lambda *_:raw,
                    target=lambda _:(self.receipt["season"],38,deadline),require_fresh=True)
        self.assertFalse(output.exists())

    def test_strict_reader_rechecks_deadline_after_download(self):
        from datetime import datetime
        from unittest.mock import patch
        deadline=stamp(self.receipt["target_deadline"])
        raw=self.archive()
        output=self.root/"downloaded"
        def get(path,token):
            return {"workflow_runs":[self.run]} if "/workflows/" in path else {"artifacts":[self.artifact]}
        with patch("current.datetime",wraps=datetime) as clock:
            clock.now.side_effect=[self.case.now,self.case.now,deadline]
            with self.assertRaisesRegex(ValueError,"Stale"):
                fetch_current(output,token="read-only",get_json=get,download=lambda *_:raw,
                    target=lambda _:(self.receipt["season"],38,deadline),require_fresh=True)
        self.assertFalse(output.exists())

    def test_reject_wrong_run(self):
        self.run["head_sha"]="b"*40
        output=self.root/"downloaded"
        with self.assertRaisesRegex(ValueError,"receipt does not match"):
            self.download(output,lambda _now:(self.receipt["season"],self.receipt["start_gameweek"],
                           stamp(self.receipt["target_deadline"])))
        self.assertFalse(output.exists())

    def test_reject_unsafe_member(self):
        raw=io.BytesIO()
        with zipfile.ZipFile(raw,"w") as z:
            z.writestr("../outside.json","{}")
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError,"Unexpected artifact path"):
                safe_extract(raw.getvalue(),Path(temp))

    def test_reject_metric_tamper(self):
        (self.root/"metrics/xpts.json").write_text("{}")
        with self.assertRaisesRegex(ValueError,"checksum"):
            verify_metrics(self.root,self.receipt)

    def test_live_clock_rechecks_deadline_after_download(self):
        from datetime import datetime
        from unittest.mock import patch
        deadline=stamp(self.receipt["target_deadline"])
        raw=self.archive()
        output=self.root/"downloaded"
        def get(path,token):
            return {"workflow_runs":[self.run]} if "/workflows/" in path else {"artifacts":[self.artifact]}
        with patch("current.datetime", wraps=datetime) as clock:
            clock.now.side_effect=[self.case.now, self.case.now, deadline]
            receipt = fetch_current(output,token="read-only",get_json=get,download=lambda *_:raw,
                    target=lambda _:(self.receipt["season"],self.receipt["start_gameweek"],deadline))
        self.assertTrue(output.exists())
        self.assertTrue(receipt["freshness"]["retained"])
