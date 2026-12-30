"""Extract and score independently sourced, immutable GW14 paired forecasts.

Offline only, stdlib; prints a compact research-only receipt. Input SHA-256
are fixed before scoring. The 130 retrospective forecasts in the original are
never used. Run: python score_paired.py INPUT.json.gz SETTLED.json.gz
"""
import gzip
import hashlib
import json
import math
import sys
from datetime import datetime
from pathlib import Path
from statistics import mean

def read(path, expected):
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("Unexpected source checksum")
    return json.loads(gzip.decompress(raw))

def timestamp(v):
    t = datetime.fromisoformat(v.replace("Z", "+00:00"))
    if t.utcoffset() is None:
        raise ValueError("Timezone required")
    return t

def require(ok):
    if not ok:
        raise ValueError("Invalid evidence contract")

def score(bundle, settled):
    gw = 14
    cutoff = timestamp(bundle['as_of_utc'])
    source = timestamp(bundle['source_as_of_utc'])
    require(bundle['eligible_for_scoring'] is True and bundle['schema'] == 'paired-live-v1')
    require(bundle['season'] == '2026-27' and settled['period']['season'].replace('–','-') == bundle['season'])
    require(source <= cutoff < timestamp(settled['source_snapshot_at']))
    for rec in bundle['source_receipts'].values():
        require(timestamp(rec['fetched_at_utc']) <= timestamp(rec['available_at_utc']) <= cutoff and rec.get('stale') is not True)
    actual = {r['id']:r for r in settled['fixtures'] if r['event']==gw}
    live = {r['id']:r for r in bundle['official_fixtures'] if r['event']==gw}
    pairs = [p for p in bundle['pairs'] if p['gameweek']==gw]
    require(len(pairs)==len(actual)==len(live)==len({p['fixture_id'] for p in pairs})==10)
    deadline = timestamp(next(r for r in bundle['official_bootstrap']['events'] if r['id']==gw)['deadline_time'])
    require(deadline == timestamp(next(r for r in settled['bootstrap']['events'] if r['id']==gw)['deadline_time']))
    errors = {'base':[], 'new':[]}; recs=[]; excluded=[]
    for p in sorted(pairs,key=lambda q:q['fixture_id']):
        fid=p['fixture_id'];f=live[fid];o=actual[fid]
        require(p['fingerprint']==bundle['fingerprint'] and timestamp(p['as_of_utc'])==cutoff)
        require(cutoff < deadline==timestamp(p['deadline_utc']) <= timestamp(p['kickoff_utc']))
        require(p['horizon']=='0-2d' and 0 < (deadline-cutoff).total_seconds()<=2*86400)
        for r in (f,o):
            require((p['home_team_id'],p['away_team_id'])==(r['team_h'],r['team_a']))
        require(timestamp(p['kickoff_utc'])==timestamp(f['kickoff_time']))
        if timestamp(p['kickoff_utc'])!=timestamp(o['kickoff_time']):
            excluded.append({'fixture_id':fid,'reason':'kickoff changed after forecast','scheduled':p['kickoff_utc'],'official_final':o['kickoff_time']});continue
        require(f.get('started') is False and f['finished'] is False and f['team_h_score'] is None and f['team_a_score'] is None)
        require(o['finished'] is True and all(type(o[n]) is int and o[n]>=0 for n in ('team_h_score','team_a_score')))
        row={k:p[k] for k in ('fixture_id','home_team_id','away_team_id','kickoff_utc')}
        for name in ('base','new'):
            a=p[name]
            require(all(type(x) in (int,float) and math.isfinite(x) for x in a.values()))
            require(abs(a['home_win']+a['away_win']+a['draw']-1)<1e-8)
            out={}
            for side,own,opp in [('home','team_h','team_a'),('away','team_a','team_h')]:
                x=a[side+'_xg'];prob=a[side+'_cs'];y=int(o[opp+'_score']==0)
                require(x>=0 and 0<prob<1)
                z=-math.log(prob) if y else -math.log1p(-prob)
                errors[name].append((z, (prob-y)**2, (x-o[own+'_score'])**2))
                out[side+'_cs']=prob;out[side+'_xg']=x
            row[name]=out
        row['home_goals']=o['team_h_score'];row['away_goals']=o['team_a_score']
        recs.append(row)
    metric={}
    for key,values in errors.items():
        ll,bs,sq=zip(*values)
        metric[key]={'cs_log_loss':mean(ll),'cs_brier':mean(bs),'goal_rmse':math.sqrt(mean(sq))}
    return {'status':'exploratory_no_promotion','gameweeks':1,'gameweek':gw,'as_of_utc':bundle['as_of_utc'],
            'deadline_utc':deadline.isoformat(),'outcome_observed_at':settled['source_snapshot_at'],'model_fingerprint':bundle['fingerprint'],
            'expected_fixtures':len(pairs),'scored_fixtures':len(recs),'exclusions':excluded,'candidate_team_sides':2*len(recs),'metrics':metric,
            'method':'Latest pre-deadline archived FDR 0–2 day edition per fixture; matched independent final scores. One gameweek only; no block confidence interval, no promotion.',
            'scores':recs}

if __name__=='__main__':
    if len(sys.argv)!=3: raise SystemExit('Supply the paired-live Drive archive and the independent settlement archive.')
    h1='9c71bacdc40b6ce8606df6e6ce31207553a001100b59cd72a007007f1bb5f17c'
    h2='4a18831a1d109ef92b549223c6ef0f06776fa1d0d45b56460041104096d4b707'
    result=score(read(sys.argv[1],h1),read(sys.argv[2],h2))
    result['input_sha256']=h1;result['settlement_sha256']=h2
    print(json.dumps(result,indent=2,allow_nan=False))
