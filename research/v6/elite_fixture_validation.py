"""Paired GW15/16 fixture scoring experiment with immutable predeadline inputs.
No selected fixture parameters tuned on GW15 or GW16 results.
"""
from collections import defaultdict,Counter
from datetime import datetime
from hashlib import sha256
import gzip,json,sys
from pathlib import Path
import numpy as np
from elite_minutes import *
from elite_fixture_sim import *
from elite_minutes_validation import eligible,archive_production,score,errors
from rolling_probability_baseline import score_dist
from start_probability_validation import prior_rounds_at_origin,calibration

PRE={15:'4a18831a1d109ef92b549223c6ef0f06776fa1d0d45b56460041104096d4b707',
     16:'7d3a8082a5c36184d95fef8acd18a7da857ffd0e819565fa1fd615408f34a129'}
ACTUAL='174ba6017de5b4ced9302c0cbc97baaf8b9538d7199bd2767ef3ee33a971c2bc'
def read(path,expected):
    raw=Path(path).read_bytes()
    if sha256(raw).hexdigest()!=expected:raise ValueError('Archive digest mismatch')
    return json.loads(gzip.decompress(raw))

def build_minutes(archive,gw):
    prior=prior_rounds_at_origin(archive,gw)
    periods={g:{r['id']:r['stats'] for r in archive['live'][str(g)]['elements']} for g in prior}
    h=eligible(periods,prior);allh=defaultdict(list)
    for g in prior:
        for p,r in periods[g].items():allh[p].append((g,r))
    roster={p['id']:p for p in archive['bootstrap']['elements']}
    ids=sorted(roster)
    if set(ids)-allh.keys():raise ValueError('Unobserved complete roster players')
    X=[];Y=[]
    for w in prior:
        if w<3:continue
        prev=eligible(periods,[g for g in prior_rounds_at_origin(archive,w) if g in periods])
        for p in sorted(prev.keys()&periods[w].keys()):
            X.append(features(prev[p],w));Y.append(outcome(periods[w][p]))
    X,Y=np.array(X),np.array(Y);hh=[allh[p] for p in ids];z=np.array([features(v,gw) for v in hh])
    pool=np.bincount(Y,minlength=len(STATES)).astype(float)+.01;pool/=pool.sum()
    w=np.array([weighted_counts(v,gw)+.5*pool for v in hh]);classes=conditional_fit(X,Y,'logistic')(z)
    pmf=np.array([complete(c,q) for c,q in zip(classes,w)])
    # Experimental official reported participation chance as a single external
    # availability multiplier, never chance * status. Unknown is unchanged.
    adjusted=pmf.copy()
    for i,p in enumerate(ids):
        chance=roster[p]['chance_of_playing_next_round']
        if chance is None:continue
        if type(chance) is not int or not 0<=chance<=100:raise ValueError('Bad injury chance')
        original=adjusted[i,MINUTES>0].sum();adjusted[i,MINUTES>0]*=chance/100;adjusted[i,0]+=original*(1-chance/100)
        summarize(adjusted[i])
    return ids,roster,hh,prior,pmf,adjusted

def empirical_from_hist(pmf,history,groups):
    return {p:points_pmf(q,h,groups) for p,q,h in zip(range(len(pmf)),pmf,history)}

def distributions(points):
    return [{int(a):float(b)/len(col) for a,b in zip(*np.unique(col,return_counts=True))} for col in points.T]

def result_metrics(preds,actual,actual_minutes=None):
    p=np.array([sum(k*v for k,v in d.items()) for d in preds]);y=np.array(actual)
    r=errors(p,y)
    from scipy.stats import spearmanr
    rho=spearmanr(p,y).statistic;r['spearman']=float(rho) if np.isfinite(rho) else None
    r['crps']=float(np.mean([score_dist(d,a)[0] for d,a in zip(preds,actual)]))
    for value in (10,15):
        probs=np.array([sum(v for k,v in d.items() if k>=value) for d in preds]);truth=y>=value
        r[f'haul_{value}_brier']=float(np.mean((probs-truth)**2));r[f'haul_{value}_calibration']=calibration(list(zip(probs.tolist(),truth.astype(int).tolist())))
    return r

def evaluate(pre_path,production_path,actual_path,gw,n):
    a=read(pre_path,PRE[gw]);b=read(actual_path,ACTUAL)
    prod,metadata=archive_production(production_path,gw,b)
    target=next(e for e in a['bootstrap']['events'] if e['id']==gw)
    if not datetime.fromisoformat(a['source_snapshot_at'])<datetime.fromisoformat(target['deadline_time']) or a['through_gameweek']>=gw: raise ValueError('Postdeadline or future archive')
    ids,roster,history,past,pmfs,adjusted=build_minutes(a,gw)
    rows,bygw=observations(a,past,roster);par=empirical_parameters(rows)
    rates=rate_model(rows,ids,[roster[p]['element_type'] for p in ids])
    actual={r['id']:r['stats'] for r in b['live'][str(gw)]['elements']};actual_roster={r['id']:r for r in b['bootstrap']['elements']}
    if any(p not in actual or p not in actual_roster or actual_roster[p]['code']!=roster[p]['code'] for p in ids):raise ValueError('Unmatched settled player identity')
    # Same actual selected production team forecast edition, timestamped predeadline.
    payload=json.loads(gzip.decompress(Path(production_path).read_bytes()))['payload']
    fs=[f for f in payload['fixtures'] if f['gameweek']==gw];ixby={p:i for i,p in enumerate(ids)};ridx={p:i for i,p in enumerate(ids)}
    if len(fs)!=10 or len({f[k] for f in fs for k in ('home_team_id','away_team_id')})!=20:raise ValueError('Simulation requires single complete slate')
    score_truth=[actual[p]['total_points'] for p in ids];m_truth=np.array([[actual[p]['minutes'],actual[p]['starts'],int(actual[p]['minutes']>0),int(actual[p]['minutes']>=60)] for p in ids])
    warm=np.array([any(r['minutes']>0 for _,r in h) for h in history])
    counts={'official_fixture_event_rows':len(rows),'official_scoring_parity_mismatch':sum(r['math_points']!=r['actual'] for r in rows),
            'bps_rows':sum('bps' in r and r['events']['minutes']>0 for r in rows),'bps_missing_played':sum(r.get('bps_missing',False) for r in rows)}
    # Empirical points baseline, same minute PMF, no fixture information.
    groups=point_groups([r['stats'] for g in past for r in a['live'][str(g)]['elements']])
    preds={}
    preds['empirical_points']=[points_pmf(q,h,groups) for q,h in zip(pmfs,history)]
    for label,law in [('joint_fixture',pmfs),('joint_fixture_chance',adjusted)]:
        result=[None]*len(ids);mn=np.zeros((len(ids),4));samples=np.zeros((n,len(ids)),np.int16);appear=np.zeros((n,len(ids)),bool)
        conv=defaultdict(list);mean_goal_error=[];minute_drift=[];point_components=defaultdict(list);bad=0
        for f in fs:
            sides=[int(f['home_team_id']),int(f['away_team_id'])]
            players=[p for p in ids if roster[p]['team'] in sides]
            if any(p not in prod or prod[p]['team_id']!=roster[p]['team'] for p in players):raise ValueError('Roster / selected forecast mismatch')
            idx=[ixby[p] for p in players];pos=[roster[p]['element_type'] for p in players];team=[np.array([i for i,p in enumerate(players) if roster[p]['team']==s]) for s in sides]
            lam=[f['model_lambda_home'],f['model_lambda_away']]
            sim=fixture_simulate(players,pos,team,law[idx],lam,rates,par,n,20261224+gw*1000+f['fixture_id'])
            pts=sim['points'];ev=sim['events'];minutes=ev['minutes']
            for j,k in enumerate(idx):
                result[k]=distributions(pts[:,j:j+1])[0]
                mn[k]=[minutes[:,j].mean(),sim['start'][:,j].mean(),(minutes[:,j]>0).mean(),(minutes[:,j]>=60).mean()]
                samples[:,k]=pts[:,j];appear[:,k]=sim['played'][:,j]
            minute_drift.extend(abs(mn[idx,0]-np.array([summarize(q)[0] for q in law[idx]])))
            mean_goal_error.extend(abs(sim['goals'].mean(axis=0)-lam))
            for k in [n//8,n//4,n//2]:
                if k>0:conv[k].extend(abs(pts[:k].mean(axis=0)-pts.mean(axis=0)))
            for k,v in ev.items():point_components[k].extend(v.mean(axis=0))
            print('GW',gw,label,'fixture',f['fixture_id'],file=sys.stderr,flush=True)
        if any(x is None for x in result):raise ValueError('Missing player forecast')
        for q in mn:
            if not 0<=q[1]<=q[2]+1e-9 or not 0<=q[3]<=q[2]+1e-9 or not q[2]+59*q[3]-1e-7<=q[0]<=59*q[2]+31*q[3]+1e-7:bad+=1
        preds[label]=result
        # Output scenario projections and correlated fixture outcomes for a separate decision benchmark.
        np.savez_compressed(f'/tmp/elite-sim-{gw}-{label}.npz',ids=np.array(ids),points=samples,played=appear,means=mn)
        if label=='joint_fixture':details={}
        details[label]={'minutes':score(mn,m_truth),'input_to_sim_minutes_mae_drift':float(np.mean(minute_drift)),'coherence_violations':bad,
                        'goal_rate_sampling_mae':float(np.mean(mean_goal_error)),'xpts_prefix_convergence':{str(k):{'mean_abs_change':float(np.mean(v)),'max_abs_change':float(max(v))} for k,v in conv.items()},
                        'mean_events':{k:float(np.mean(v)) for k,v in point_components.items()}}
    out={'gw':gw,'prearchive_sha256':PRE[gw],'selected_production_calculated_at':metadata['calculated_at'],'source_snapshot_at':a['source_snapshot_at'],'deadline':target['deadline_time'],
         'source_time_skew_hours':(datetime.fromisoformat(metadata['calculated_at'])-datetime.fromisoformat(a['source_snapshot_at'])).total_seconds()/3600,
         'rows':len(ids),'prior_weeks':past,'event_integrity':counts,'simulation_details':details,'coverage':{'warm':int(warm.sum()),'cold':int((~warm).sum())},
         'metrics':{},'sample_count_per_fixture':n}
    for c,mask in [('all',np.ones(len(ids),bool)),('warm',warm),('cold',~warm)]:
        ii=np.flatnonzero(mask);truth=[score_truth[i] for i in ii]
        out['metrics'][c]={'production':errors([prod[ids[i]]['analytical_xpts'] for i in ii],truth)}
        out['metrics'][c].update({k:result_metrics([v[i] for i in ii],truth) for k,v in preds.items()})
    return out

if __name__=='__main__':
    p15,prod15,p16,prod16,actual,n=sys.argv[1:]
    print(json.dumps({'scope':'retrospective research only; historical predeadline input archives; prototype created after settlement','validation':[evaluate(p15,prod15,actual,15,int(n)),evaluate(p16,prod16,actual,16,int(n))]},indent=2,allow_nan=False))
