"""Offline contract, release isolation, component parity and rollback checks."""
from datetime import datetime,timedelta
import gzip,json,sys,unittest,subprocess
from pathlib import Path
from hashlib import sha256
from dataclasses import fields
from unittest.mock import patch
from shadow import metrics

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).parent
PATH=ROOT/'exports/metrics_current/current-predictions.json.gz'
STAMP=datetime.fromisoformat('2026-12-18T15:53:00Z')
SHA='986586e3bdc2e53d83fa9451ef5e78fac065ee816f487d48d5431bbb762d2ada'
def read(**kw):
    args=dict(now=STAMP,expected_sha256=SHA,gameweek=16,season='2026-27')
    return metrics.open_bank(PATH,**{**args,**kw})

summary={}
class Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank=read()

    def test_archive(self):
        inv=json.load(gzip.open(HERE/'inventory.json.gz'))
        hub=inv['MY-FPL-DATA']
        checked=0
        for path,(expected,_) in hub['files'].items():
            if '!' in path or '.ipynb@' in path:
                continue
            buf=subprocess.check_output(['git','-C',str(ROOT),'show',hub['commit']+':'+path])
            self.assertEqual(sha256(buf).hexdigest(),expected,path)
            checked+=1
        summary['rollback_source_files']=checked
        summary['revisions']={k:r['commit'] for k,r in inv.items()}

    def test_isolation(self):
        self.assertFalse(any(k.startswith(('fpl_vortex_core','consumer.')) for k in sys.modules))
        self.assertFalse(hasattr(metrics,'optimize_squad'))

    def test_invalid_edition(self):
        for kwargs in [dict(expected_sha256='0'*64),dict(season='2025-26'),dict(gameweek=17),
                       dict(now=STAMP+timedelta(hours=13)),dict(now=STAMP-timedelta(hours=1))]:
            with self.assertRaises(ValueError):
                read(**kwargs)

    def test_semantics(self):
        doc=json.loads(gzip.decompress(PATH.read_bytes()))
        with patch.object(metrics.json,'loads',return_value=doc):
            with patch.dict(doc['player_history'][0],gameweek=16),self.assertRaises(ValueError):
                read()
            with patch.dict(doc['metadata']['selected_math'],player_forecast='unknown'),self.assertRaises(ValueError):
                read()
            with patch.dict(doc['tables']['team_fixture'][0],model_lambda_home=0),self.assertRaises(ValueError):
                read()
            with patch.dict(doc['tables']['player_fixture'][0],bonus_points=999),self.assertRaises(ValueError):
                read()
            with patch.dict(doc['metadata'],settled_history_gameweeks=[15]),self.assertRaises(ValueError):
                read()
            rows=doc['tables']['team_fixture']
            rows.insert(0,rows[0])
            with self.assertRaises(ValueError):
                read()

    def test_rows(self):
        b=self.bank
        zero=0
        doc=json.loads(gzip.decompress(PATH.read_bytes()))
        for r in doc['tables']['player_gameweek']:
            row=b.player(r['player_id'],r['gameweek'])
            self.assertEqual(row['xpts'],r['analytical_xpts'])
            self.assertEqual(row['xmins'],r['expected_minutes'])
            if row['xmins']:
                self.assertAlmostEqual(row['xpts_per_minute']*row['xmins'],row['xpts'])
            else:
                self.assertIsNone(row['xpts_per_minute'])
                zero+=r['gameweek']==16
        self.assertEqual(zero,277)
        summary.update(zero_minutes_gw16=zero,rows={k:len(v) for k,v in doc['tables'].items()},
                       source_sha256=SHA,through_history=15,edition_replay=STAMP.isoformat())
        with self.assertRaises(TypeError):
            b.player(1,16)['fixtures'][0]['bonus_points']=1
        with self.assertRaises(KeyError):
            b.team(1,15)
        self.assertEqual(len(b.team(1,16)),1)

    def test_rules(self):
        data={f.name:0 for f in fields(metrics.FixtureEvents)}
        data.update(minutes=60,clean_sheets=1,defensive_contribution=10)
        self.assertEqual(sum(metrics.score_fixture('2026-27','DEF',metrics.FixtureEvents(**data)).values()),8)
        with self.assertRaises(ValueError):
            metrics.calculate(target_gameweek=15,settled_gameweeks=[15])

if __name__=='__main__':
    result=unittest.main(exit=False).result
    if not result.wasSuccessful():
        raise SystemExit(1)
    summary.update(tests_passed=result.testsRun)
    (HERE/'shadow_validation.json').write_text(json.dumps(summary,indent=2)+'\n')
