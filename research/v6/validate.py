"""Run against the installed wheel, with the repository outside sys.path."""
from pathlib import Path
from datetime import datetime,timedelta
import gzip,json,sys,unittest
from hashlib import sha256
from collections import Counter
from math import isclose
from vortex_math import metrics
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'fpl_vortex_core/src'))
from fpl_vortex_core.adapters import _portable_v5_math as reference

args=dict(archive_path='independent_data/archive/latest.json.gz',team_path='exports/metrics_current/current-predictions.json.gz',archive_sha256='7d3a8082a5c36184d95fef8acd18a7da857ffd0e819565fa1fd615408f34a129',forecast_sha256='986586e3bdc2e53d83fa9451ef5e78fac065ee816f487d48d5431bbb762d2ada',season='2026-27',gameweek=16,now=datetime.fromisoformat('2026-12-18T15:55:00Z'))
for key in ('archive_path','team_path'):
    args[key]=ROOT/args[key]
report={}
def plain(obj):
    return json.dumps(obj,default=dict,allow_nan=False,sort_keys=True,separators=(',',':')).encode()

class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b=metrics.open_bank(**args)

    def test_edition(self):
        for item in [dict(gameweek=17),dict(season='2025-26'),dict(archive_sha256='0'*64),
                     dict(forecast_sha256='0'*64),dict(now=args['now']+timedelta(hours=13)),
                     dict(now=args['now']-timedelta(hours=1))]:
            with self.assertRaises(ValueError):
                metrics.open_bank(**{**args,**item})

    def test_bad_history(self):
        b=self.b
        history=b._history[1]
        for h in ([],history[::-1],history+[history[-1]],history+[dict(history[-1],gameweek=16)]):
            with self.assertRaises(ValueError):
                metrics.calculate(player=b._players[1],history=h,team_fixture=b.team(1,16)[0],gameweek=16)

    def test_unavailable(self):
        b=self.b
        with self.assertRaises(TypeError):
            b.player(1,16)['xpts']=9
        with self.assertRaises(KeyError):
            b.player(1,15)
        with self.assertRaises(ValueError):
            b.horizon(1,24)
        with self.assertRaises(ValueError):
            metrics.odds(-1,1)

    def test_blank_double_pending(self):
        b=self.b
        key=(1,16)
        fx=b._teams[key]
        single=b.player(1,16)
        try:
            b._teams[key]=[]
            self.assertEqual(b.player(1,16)['coverage'],'blank')
            self.assertEqual(b.player(1,16)['xpts'],0)
            b._teams[key]=fx+[dict(fx[0],fixture_id=990)]
            self.assertEqual(b.player(1,16)['xpts'],2*single['xpts'])
            b._pending.add(key)
            self.assertIsNone(b.horizon(1,3)['xpts'])
        finally:
            b._teams[key]=fx
            b._pending.discard(key)

    def test_full_edition(self):
        b=self.b
        count=Counter()
        rows=[]
        football=[]
        for w in range(16,39):
            for tid in sorted(b._ids):
                for t in b.team(tid,w):
                    o=t['odds']
                    self.assertAlmostEqual(sum(o[k+'_probability'] for k in ['home_win','away_win','draw']),1)
                    football.append(t)
            for pid in b.player_ids:
                p=b._players[pid]
                r=b.player(pid,w)
                count[r['coverage']]+=1
                if w==16:
                    rows.append(r)
                if not r['xmins']:
                    self.assertIsNone(r['xpts_per_minute'])
                else:
                    self.assertAlmostEqual(r['xpts_per_minute']*r['xmins'],r['xpts'])
                for fx,t in zip(r['fixtures'],b.team(p['team'],w),strict=True):
                    hist=b._history[pid]
                    raw={k:sum(float(h[k]) for h in hist) for k in (*metrics._FIELDS,'appearances',
                         'yellow_cards','red_cards','defensive_contribution_hits')}
                    raw.update({k:p[k] for k in ('status','chance_of_playing_next_round','element_type')})
                    m=reference.xmins_estimate(raw,{'history':hist})[0]
                    ctx=dict(attack_fdr=round(t['attack_fdr']),cs_probability=t['clean_sheet_probability'])
                    full=reference.fixture_projection(raw,{}, {},ctx['attack_fdr'],m,t['home'],fixture_context=ctx)
                    for key,metric in [('def_contrib','defcon_points'),('discipline','discipline_points')]:
                        self.assertAlmostEqual(full['components'][key],round(fx[metric],2))
                    for key in ['yellow_cards','red_cards','defensive_contribution_hits','appearances']:
                        raw.pop(key)
                    expected=reference.fixture_projection(raw,{}, {},ctx['attack_fdr'],m,t['home'],fixture_context=ctx)
                    self.assertEqual(m,r['xmins'])
                    self.assertEqual(expected['xpts'],fx['xpts'])
                    count['matched_fixture_values']+=1
        self.assertEqual(count['matched_fixture_values'],15709)
        self.assertEqual(len(football),460)
        sample=plain(dict(metadata=b.metadata,players=rows,teams=[f for f in football if f['gameweek']==16]))
        (HERE/'gw16-provisional.json.gz').write_bytes(gzip.compress(sample,mtime=0))
        report.update(count,team_fixtures=len(football)//2,gw16_players=len(rows),
                      gw16_zero_minutes=sum(r['xmins']==0 for r in rows),
                      gw16_json_sha256=sha256(sample).hexdigest(),metadata=b.metadata)

if __name__=='__main__':
    result=unittest.main(exit=False).result
    if not result.wasSuccessful():
        raise SystemExit(1)
    report['tests_passed']=result.testsRun
    (HERE/'validation.json').write_text(json.dumps(report,default=dict,indent=2)+'\n')
