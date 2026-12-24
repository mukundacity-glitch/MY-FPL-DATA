"""Standalone, immutable research capture and settlement. Never called by production."""
from collections import defaultdict
from datetime import datetime,timezone,timedelta
from hashlib import sha256
from pathlib import Path
import argparse,gzip,json
import numpy as np
from elite_minutes import *
from elite_lineup import condition_team
from elite_minutes_validation import eligible,score,errors
from start_probability_validation import prior_rounds_at_origin

def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def read_archive(path):
    raw=Path(path).read_bytes();return json.loads(gzip.decompress(raw)),sha256(raw).hexdigest()
def freeze(path,payload):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as f:f.write(canonical({'sha256':sha256(canonical(payload)).hexdigest(),'payload':payload})+b'\n')
def one_round(archive,gw,settled=True):
    fixtures=[f for f in archive['fixtures'] if f['event']==gw]
    if len(fixtures)!=10 or len({f[k] for f in fixtures for k in ('team_h','team_a')})!=20:return False
    e=next(e for e in archive['bootstrap']['events'] if e['id']==gw)
    return not settled or (e['finished'] is True and e['data_checked'] is True and all(f['finished'] is True for f in fixtures))
def capture(archive_path,source_commit,output):
    a,digest=read_archive(archive_path);now=datetime.now(timezone.utc);gw=a['next_gameweek']
    if type(gw)!=int or not 4<=gw<=38:raise ValueError('Unsupported target')
    e=next(e for e in a['bootstrap']['events'] if e['id']==gw);deadline=datetime.fromisoformat(e['deadline_time'])
    ts=datetime.fromisoformat(a['source_snapshot_at'])
    if not ts<=now<deadline or now-ts>timedelta(hours=8) or a['through_gameweek']>=gw or not one_round(a,gw,False):
        raise ValueError('Stale, postdeadline, unsettled identity or unsupported blank/double target')
    # Use only complete earlier fixture slates. Missing or double slates are never treated as zero.
    past=[g for g in prior_rounds_at_origin(a,gw) if g<=a['through_gameweek'] and one_round(a,g)]
    rounds={g:{p['id']:p['stats'] for p in a['live'][str(g)]['elements']} for g in past}
    X=[];Y=[]
    for w in past:
        if w<3:continue
        prev=eligible(rounds,[g for g in prior_rounds_at_origin(a,w) if g in rounds])
        for p in sorted(prev.keys()&rounds[w].keys()):
            X.append(features(prev[p],w));Y.append(outcome(rounds[w][p]))
    if len(Y)<100:raise ValueError('Insufficient historical fit')
    X=np.array(X);Y=np.array(Y)
    h=defaultdict(list)
    for g in past:
        for p,r in rounds[g].items():h[p].append((g,r))
    roster={p['id']:p for p in a['bootstrap']['elements']};ids=sorted(roster.keys()&h.keys())
    if len(roster)!=len(a['bootstrap']['elements']):raise ValueError('Duplicate player ID')
    pool=np.bincount(Y,minlength=len(STATES)).astype(float)+.01;pool/=pool.sum()
    z=np.array([features(h[p],gw) for p in ids]);weights=np.array([weighted_counts(h[p],gw)+.5*pool for p in ids])
    c=conditional_fit(X,Y,'logistic')(z);pmf=np.array([complete(a,b) for a,b in zip(c,weights)])
    # Keep the independent conditional logistic and full-team conditional variant
    # separately: neither has passed the production acceptance gate.
    conditioned={}
    for team in {r['team'] for r in roster.values()}:
        ix=[i for i,p in enumerate(ids) if roster[p]['team']==team]
        if len(ix)!=sum(r['team']==team for r in roster.values()):continue
        try:q=condition_team(pmf[ix],[roster[ids[i]]['element_type'] for i in ix])
        except ValueError:continue
        conditioned.update(zip((ids[i] for i in ix),q))
    points=point_groups([r for g in past for r in rounds[g].values()])
    rows=[]
    for i,p in enumerate(ids):
        player=roster[p]
        def one(lo):
            values=summarize(lo).tolist();d=points_pmf(lo,h[p],points)
            return {'xmins':values[0],'start':values[1],'appearance':values[2],'sixty':values[3],
                    'pmf':lo.tolist(),'xpts':sum(k*v for k,v in d.items()),'points_pmf':d}
        rows.append({'player_id':p,'player_code':player['code'],'team_id':player['team'],'position':player['element_type'],
                     'cold_no_prior_play':not any(r['minutes']>0 for _,r in h[p]),'logistic':one(pmf[i]),
                     'conditional_XI':one(conditioned[p]) if p in conditioned else None})
    finished=datetime.now(timezone.utc)
    if finished>=deadline:raise ValueError('Capture finished after deadline')
    code={name:sha256((Path(__file__).parent/name).read_bytes()).hexdigest() for name in ('elite_minutes.py','elite_lineup.py','elite_shadow.py','elite_minutes_validation.py')}
    payload={'scope':'prospective_research_only_no_activation','origin_gameweek':gw,'deadline':e['deadline_time'],'captured_at':finished.isoformat(),'source_snapshot_at':a['source_snapshot_at'],
             'source_git_commit':source_commit,'archive_sha256':digest,'provider_commit':a['source_commit'],'code_sha256':code,
             'training_rows':len(Y),'prior_weeks':past,'roster_count':len(roster),'missing_history_ids':sorted(roster.keys()-h.keys()),
             'fixture_identity':{str(f['id']):[f['team_h'],f['team_a']] for f in a['fixtures'] if f['event']==gw},'rows':rows}
    freeze(output,payload)
    print('Captured',gw,len(rows),'of',len(roster),'players at',finished.isoformat())

def settle(receipt_path,archive_path,output):
    r=json.loads(Path(receipt_path).read_text());p=r['payload']
    if sha256(canonical(p)).hexdigest()!=r['sha256']:raise ValueError('Changed predeadline record')
    a,digest=read_archive(archive_path);gw=p['origin_gameweek'];deadline=datetime.fromisoformat(p['deadline'])
    if datetime.fromisoformat(p['captured_at'])>=deadline or not one_round(a,gw) or a['through_gameweek']<gw:raise ValueError('Missing settled target')
    if p['fixture_identity']!={str(f['id']):[f['team_h'],f['team_a']] for f in a['fixtures'] if f['event']==gw}:raise ValueError('Fixture identity changed')
    roster={x['id']:x for x in a['bootstrap']['elements']};actual={x['id']:x['stats'] for x in a['live'][str(gw)]['elements']}
    rows=[]
    for row in p['rows']:
        i=row['player_id']
        if i not in actual or i not in roster or roster[i]['code']!=row['player_code']:continue
        rows.append((row,actual[i]))
    out={}
    for model in ('logistic','conditional_XI'):
        for cohort,allow in [('all',lambda x:True),('warm',lambda x:not x['cold_no_prior_play']),('cold',lambda x:x['cold_no_prior_play'])]:
            pairs=[(r[model],y) for r,y in rows if r[model] is not None and allow(r)]
            if not pairs:continue
            pmf=np.array([r['pmf'] for r,y in pairs]);truth=np.array([[y['minutes'],y['starts'],int(y['minutes']>0),int(y['minutes']>=60)] for r,y in pairs])
            pts=[{int(k):v for k,v in r['points_pmf'].items()} for r,y in pairs]
            out[model+'_'+cohort]=score(np.array([summarize(v) for v in pmf]),truth,pmf,pts,[y['total_points'] for r,y in pairs])
    freeze(output,{'scope':'prospective_research_settlement','gameweek':gw,'receipt_sha256':r['sha256'],'actual_archive_sha256':digest,'matched':len(rows),'source_rows':len(p['rows']),'scores':out})
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='command',required=True)
    c=sub.add_parser('capture');c.add_argument('archive');c.add_argument('source_commit');c.add_argument('output')
    s=sub.add_parser('settle');s.add_argument('receipt');s.add_argument('archive');s.add_argument('output')
    args=parser.parse_args()
    if args.command=='capture':capture(args.archive,args.source_commit,args.output)
    else:settle(args.receipt,args.archive,args.output)
