"""Fail-closed prospective research acceptance receipt; never changes release flags."""
from hashlib import sha256
from pathlib import Path
import argparse,json
import numpy as np
from elite_shadow import canonical

LIMITS={'points_mae':.05,'points_rmse':.05,'minutes_mae':.5,'minutes_rmse':.5}
EVENT_MARGIN={'start_brier':.005,'appearance_brier':.005,'sixty_brier':.005,
              'start_logloss':.01,'appearance_logloss':.01,'sixty_logloss':.01}

def unpack(path):
    r=json.loads(Path(path).read_text());p=r['payload']
    if sha256(canonical(p)).hexdigest()!=r['sha256']:raise ValueError('Receipt checksum mismatch')
    return r

def pooled_delta(rows,idx,key):
    selected=[rows[i] for i in idx];n=sum(x['n'] for x in selected)
    a=sum(x['n']*x[key][0]**(2 if key.endswith('rmse') else 1) for x in selected)/n
    b=sum(x['n']*x[key][1]**(2 if key.endswith('rmse') else 1) for x in selected)/n
    return float(np.sqrt(a)-np.sqrt(b) if key.endswith('rmse') else a-b)

def evaluate(pairs,minimum=6,coverage=.98,seed=20261224):
    """Pairs are (immutable receipt, settlement). Optional production
    probability/decision validation is not inferred from total point scores.
    One block per settled GW; equal forecast definition must be frozen before kickoff.
    """
    if minimum<6 or not .95<=coverage<=1:raise ValueError('Invalid preregistered gate thresholds')
    seen=set();code=None;rows=[];blockers=[]
    for receipt,settlement in pairs:
        p=receipt['payload'];s=settlement['payload']
        if s['receipt_sha256']!=receipt['sha256'] or s['gameweek']!=p['origin_gameweek']:raise ValueError('Identity mismatch')
        from datetime import datetime
        if datetime.fromisoformat(p['captured_at'])>=datetime.fromisoformat(p['deadline']):raise ValueError('Postdeadline forecast')
        if p['origin_gameweek'] in seen:raise ValueError('Repeated gameweek block')
        seen.add(p['origin_gameweek'])
        if code is None:code=p['code_sha256']
        if p['code_sha256']!=code:raise ValueError('Changed candidate code within prospective series')
        if s['matched']/s['forecast_rows']<coverage:blockers.append(f"GW{s['gameweek']} coverage")
        m=s['metrics']['all']
        if m['coherence_violations']!=0:blockers.append(f"GW{s['gameweek']} mathematical violation")
        pp=m['production_points'];cp=m['candidate_points'];pm=m['production_minutes'];cm=m['candidate_minutes']
        rows.append({'n':m['rows'],'gw':s['gameweek'],'points_mae':(cp['mae'],pp['mae']),'points_rmse':(cp['rmse'],pp['rmse']),
                     'minutes_mae':(cm['minutes_mae'],pm['mae']),'minutes_rmse':(cm['minutes_rmse'],pm['rmse'])})
    if len(rows)<minimum:blockers.append(f'{len(rows)}/{minimum} qualifying prospective blocks')
    summary={}
    if rows:
        rng=np.random.default_rng(seed);ix=list(range(len(rows)));draws=rng.integers(0,len(rows),(3000,len(rows)))
        for key,margin in LIMITS.items():
            delta=pooled_delta(rows,ix,key);dist=[pooled_delta(rows,d,key) for d in draws];lo,hi=np.quantile(dist,[.025,.975])
            summary[key]={'candidate_minus_production':delta,'paired_GW_bootstrap_95':[float(lo),float(hi)],'noninferiority_margin':margin,'passed':len(rows)>=minimum and hi<=margin}
            if not summary[key]['passed']:blockers.append(key+' noninferiority not demonstrated')
    if not any(v['passed'] and v['paired_GW_bootstrap_95'][1]<0 for v in summary.values()):blockers.append('No independently demonstrated primary-metric improvement')
    # Current selected-production archive does not contain the event marginals.
    # Do not construct an artificial reference or approve decisions on synthetic teams.
    blockers.extend(['Matched production event probability, calibration and haul comparison unavailable',
                     'Multi-round authenticated historical/prospective manager decision quality unverified',
                     'Independent external comparative superiority unverified'])
    return {'scope':'research gate, no release authority','gameweeks':sorted(seen),'rows':sum(r['n'] for r in rows),'minimum_gws':minimum,'minimum_identity_coverage':coverage,'limits':LIMITS,'event_limits':EVENT_MARGIN,
            'metrics':summary,'blockers':blockers,'promotion_recommendation':'WITHHOLD','production_activation':False}
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('files',nargs='*');a=parser.parse_args()
    if len(a.files)%2:raise ValueError('Supply receipt/settlement pairs')
    print(json.dumps(evaluate([(unpack(a.files[i]),unpack(a.files[i+1])) for i in range(0,len(a.files),2)]),indent=2,allow_nan=False))
