"""Chronological, pinned-data research; reproduces results with no network access.
Selection GW10–12; review GW13–15; GW16 retrospective predeadline archive replay.
Earlier review outcomes were already inspected in prior experiments; no claim of untouched holdout.
"""
from collections import defaultdict, Counter
from datetime import datetime
from hashlib import sha256
from pathlib import Path
import gzip,json,sys
import numpy as np
from scipy.optimize import minimize
from scipy.stats import spearmanr
from sklearn import __version__ as sklearn_version
from scipy import __version__ as scipy_version
from elite_minutes import *
from joint_minutes_validation import PRIOR, BEFORE, ACTUAL, read, validate
from rolling_probability_baseline import load_rounds
from start_probability_validation import prior_rounds_at_origin, calibration
from vortex_math._core.player import xmins_estimate, _appearance_components
from vortex_math._core.start_probability import candidate_start_probability

PROD_SHA={15:'e08c7173853ae16742c92d58fea5a250273870148a213269fb4d4dc48cb73b1f',
          16:'5aa810f68417be6a5929a13d273eed559eb07472f61279061171b9f4e53ae635'}
MARGINS={'minutes_mae':0.5,'start_brier':.005,'appearance_brier':.005,'sixty_brier':.005,
         'minutes_rmse':.5,'start_logloss':.01,'appearance_logloss':.01,'sixty_logloss':.01}
def archive_production(path,gw,source):
    raw=Path(path).read_bytes()
    if sha256(raw).hexdigest()!=PROD_SHA[gw]: raise ValueError('Selected edition digest mismatch')
    obj=json.loads(gzip.decompress(raw));p=obj['payload']
    if sha256(json.dumps(p,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()!=obj['sha256']:
        raise ValueError('Selected payload digest mismatch')
    m=p['metadata'];event=next(r for r in source['bootstrap']['events'] if r['id']==gw)
    deadline=datetime.fromisoformat(event['deadline_time'])
    if m['season']!='2026-27' or m['start_gameweek']!=gw or datetime.fromisoformat(m['target_deadline'])!=deadline or datetime.fromisoformat(m['calculated_at'])>=deadline:
        raise ValueError('Selected edition identity/chronology mismatch')
    expected={f['id']:(f['team_h'],f['team_a']) for f in source['fixtures'] if f['event']==gw}
    claimed={f['fixture_id']:(f['home_team_id'],f['away_team_id']) for f in p['fixtures'] if f['gameweek']==gw}
    if claimed!=expected: raise ValueError('Fixture mismatch')
    rows=[r for r in p['players'] if r['gameweek']==gw and r['coverage']=='complete' and r['fixture_count']==1]
    if len({r['player_id'] for r in rows})!=len(rows):raise ValueError('Duplicate production row')
    return {r['player_id']:r for r in rows},m

def eligible(rounds,weeks):
    h=defaultdict(list)
    for gw in weeks:
        for pid,r in rounds[gw].items():h[pid].append((gw,r))
    return {pid:rows for pid,rows in h.items() if any(r['minutes']>0 for _,r in rows)}

def errors(mean,actual):
    d=np.array(mean)-np.array(actual)
    return dict(mae=float(np.mean(abs(d))),rmse=float(np.sqrt(np.mean(d*d))),bias=float(np.mean(d)))

def score(pred,truth,pmf=None,points=None,actual_points=None):
    m=errors(pred[:,0],truth[:,0]);out={'rows':len(truth),'minutes_mae':m['mae'],'minutes_rmse':m['rmse'],'minutes_bias':m['bias']}
    for j,key in enumerate(('start','appearance','sixty'),1):
        p=pred[:,j]; y=truth[:,j];q=np.clip(p,1e-12,1-1e-12)
        out[key+'_brier']=float(np.mean((p-y)**2));out[key+'_logloss']=float(-np.mean(y*np.log(q)+(1-y)*np.log(1-q)))
        out[key+'_calibration']=calibration(list(zip(p.tolist(),y.tolist())))
    if pmf is not None:
        # Discrete CRPS in minutes; PMF log loss for exact integer state.
        cdf=np.cumsum(np.stack([pmf[:,MINUTES==m].sum(axis=1) for m in range(91)],axis=1),axis=1)
        out['minutes_crps']=float(np.mean(np.sum((cdf[:,:90]-(np.arange(90)[None,:]>=truth[:,0,None]))**2,axis=1)))
        out['coherence_violations']=int(np.sum((pred[:,1]>pred[:,2]+1e-8)|(pred[:,3]>pred[:,2]+1e-8)|(pred[:,0]<pred[:,2]+59*pred[:,3]-1e-8)|(pred[:,0]>59*pred[:,2]+31*pred[:,3]+1e-8)))
    if points is not None:
        from rolling_probability_baseline import score_dist
        p=np.array([sum(k*v for k,v in r.items()) for r in points])
        out['xpts']=errors(p,actual_points)
        out['xpts']['spearman']=float(spearmanr(p,actual_points).statistic)
        out['xpts']['crps']=float(np.mean([score_dist(r,a)[0] for r,a in zip(points,actual_points)]))
        for lim in (10,15):out['xpts'][f'haul_{lim}_brier']=float(np.mean([(sum(v for k,v in r.items() if k>=lim)-(a>=lim))**2 for r,a in zip(points,actual_points)]))
    return out

def metric_loss(p,y):
    """Fixed selection criterion: mean proper event Brier plus minutes squared rescaled."""
    return np.mean((p[:,0]-y[:,0])**2/8100+np.sum((p[:,1:]-y[:,1:])**2,axis=1))

def main(paths):
    prior,fore,actual,p15,p16=paths
    recheck=validate(prior,fore,actual)
    raw,archive=read(prior,PRIOR); _,f16=read(fore,BEFORE); _,settled=read(actual,ACTUAL)
    rounds=load_rounds(raw,PRIOR);rounds[16]={p['id']:p['stats'] for p in settled['live']['16']['elements']}
    production={};production_meta={}
    for gw,path in [(15,p15),(16,p16)]:
        production[gw],production_meta[gw]=archive_production(path,gw,settled)
    old={r['player_id']:r for r in f16['players']}
    # Build only historical feature/label pairs. Availability at the target fold checked below.
    samples={}
    for gw in range(3,16):
        hist=eligible(rounds,prior_rounds_at_origin(archive,gw))
        ids=sorted(hist.keys()&rounds[gw].keys())
        samples[gw]=(np.array([features(hist[p],gw) for p in ids]),np.array([outcome(rounds[gw][p]) for p in ids]))
    folds={}; selection=[]; models=None; blend_weights=None; reliability=None
    for gw in range(10,17):
        past=prior_rounds_at_origin(archive,gw); hist=eligible(rounds,past)
        ids=sorted(hist.keys()&rounds[gw].keys()&(old.keys() if gw==16 else hist.keys()))
        X=np.concatenate([samples[w][0] for w in past if w in samples]); Y=np.concatenate([samples[w][1] for w in past if w in samples])
        h=[hist[p] for p in ids]; yrows=[rounds[gw][p] for p in ids]
        y=np.array([[r['minutes'],r['starts'],int(r['minutes']>0),int(r['minutes']>=60)] for r in yrows])
        poolrows=[r for w in past for p,r in rounds[w].items() if p in hist]
        pri=float(np.mean([r['starts'] for r in poolrows]))
        xmins={p:old[p]['xmins'] if gw==16 else xmins_estimate({}, {'history':[r for _,r in hist[p]]})[0] for p in ids}
        base=np.array([[xmins[p],candidate_start_probability([(w,bool(r['starts'])) for w,r in hist[p]],target_gameweek=gw,prior_probability=pri,prior_weight=.5,half_life=1.5),
                        *( (old[p]['fixtures'][0]['appearance_probability'],old[p]['fixtures'][0]['sixty_probability']) if gw==16 else _appearance_components(xmins[p])[1:] )] for p in ids])
        pmfs=model_forecasts(X,Y,h,gw)
        from vortex_math import metrics
        tilt=metrics.candidate_joint_minutes_distributions({p:hist[p] for p in ids},xmins,gw,single_fixture_round=True)
        pmfs['tilt']=np.array([[tilt[p]['pmf'].get(k,0.) for k in STATES] for p in ids])
        # An ablation: remove recency, keep career-to-date and duration means.
        counts=np.array([weighted_counts(a,gw) for a in h]);pool=np.bincount(Y,minlength=len(STATES)).astype(float)+.01;pool/=pool.sum(); weights=counts+.5*pool
        use=[0,5,6,7,8,11,12];z=np.array([features(a,gw) for a in h])
        probs=conditional_fit(X[:,use],Y,'logistic')(z[:,use])
        pmfs['logistic_no_recency']=np.array([complete(p,w) for p,w in zip(probs,weights)])
        metrics_by={k:np.array([summarize(r) for r in v]) for k,v in pmfs.items()}
        if gw<=12:selection.append((metrics_by,y))
        if gw==13:
            models=['empirical','hierarchical_eb','logistic','boosting','hazard','tilt']
            # All model predictions in selection are strictly OOF by GW.
            preds=np.concatenate([np.stack([p[k] for k in models],axis=1) for p,y0 in selection]);yt=np.concatenate([y0 for p,y0 in selection])
            losses=np.array([metric_loss(preds[:,j,:],yt) for j in range(len(models))])
            reliability=(1/np.maximum(losses,1e-8));reliability/=reliability.sum()
            objective=lambda w:metric_loss(np.einsum('nkd,k->nd',preds,w),yt)
            fit=minimize(objective,np.full(len(models),1/len(models)),bounds=[(0,1)]*len(models),constraints=[{'type':'eq','fun':lambda w:w.sum()-1}],method='SLSQP',options={'ftol':1e-12})
            if not fit.success:raise RuntimeError(fit.message)
            blend_weights=np.maximum(fit.x,0);blend_weights/=blend_weights.sum()
        if gw>=13:
            for name,w in [('soft_reconciliation',reliability),('oof_stack',blend_weights)]:
                pmfs[name]=sum(q*pmfs[k] for q,k in zip(w,models));metrics_by[name]=np.array([summarize(r) for r in pmfs[name]])
        scores={'v6_reference':score(base,y)}
        pts_actual=[r['total_points'] for r in yrows]
        dist={}
        groups=point_groups(poolrows)
        for k,pmf in pmfs.items():
            point_dists=[points_pmf(p,hh,groups) for p,hh in zip(pmf,h)]
            scores[k]=score(metrics_by[k],y,pmf,point_dists,pts_actual)
            dist[k]=point_dists
        selected={}
        if gw in production:
            ix=[j for j,p in enumerate(ids) if p in production[gw]]
            pr=[production[gw][ids[j]] for j in ix];actual_points=np.array(pts_actual)[ix]
            selected={'matched':len(ix),'production_xmins':errors([r['expected_minutes'] for r in pr],y[ix,0]),'production_xpts':errors([r['analytical_xpts'] for r in pr],actual_points),
                      'v6_xmins_same_cohort':errors(base[ix,0],y[ix,0]),
                      'challenger_xmins_same_cohort':{k:errors(v[ix,0],y[ix,0]) for k,v in metrics_by.items()},
                      'challenger_xpts_same_cohort':{k:errors([sum(p*v for p,v in dist[k][j].items()) for j in ix],actual_points) for k in dist}}
            if gw==16:selected['v6_xpts_same_cohort']=errors([old[ids[j]]['xpts'] for j in ix],actual_points)
        # Store paired rows for block bootstrap; price and current injury metadata intentionally excluded historically.
        folds[gw]={'prior_weeks':past,'training_rows':len(Y),'eligible_rows':len(ids),'official_outcome_rows':len(rounds[gw]),'scores':scores,'selected_production':selected,
                   '_pred':dict(v6_reference=base,**metrics_by),'_truth':y}
        print('GW',gw,'rows',len(ids),'train',len(Y),'MAE',round(scores['logistic']['minutes_mae'],3),file=sys.stderr,flush=True)
    review=range(13,17);keys=folds[13]['_pred'].keys()
    agg={};bootstrap={};rng=np.random.default_rng(20261224)
    for key in keys:
        p=np.concatenate([folds[g]['_pred'][key] for g in review]);truth=np.concatenate([folds[g]['_truth'] for g in review])
        agg[key]=score(p,truth)
        if key=='v6_reference':continue
        blocks=[]
        for g in review:
            a=folds[g]['_pred'][key];b=folds[g]['_pred']['v6_reference'];t=folds[g]['_truth']
            blocks.append(np.column_stack((abs(a[:,0]-t[:,0])-abs(b[:,0]-t[:,0]),(a[:,1:]-t[:,1:])**2-(b[:,1:]-t[:,1:])**2)))
        draws=rng.integers(0,len(blocks),(2000,len(blocks)));d=np.array([np.concatenate([blocks[i] for i in ix]).mean(axis=0) for ix in draws])
        bootstrap[key]={k:[float(x) for x in np.quantile(d[:,j],[.025,.975])] for j,k in enumerate(['minutes_mae','start_brier','appearance_brier','sixty_brier'])}
    for f in folds.values():del f['_pred'];del f['_truth']
    output={'scope':'research_only_no_activation','archive_pins':{'history':PRIOR,'v6_gw16':BEFORE,'settled':ACTUAL,'production':PROD_SHA}, 'production_metadata':production_meta,
            'versions':{'numpy':np.__version__,'scipy':scipy_version,'scikit_learn':sklearn_version},'reproduced':recheck['holdout']['coherence'],
            'coverage_gw16':{'forecast_rows':len(old),'prior_appeared':folds[16]['eligible_rows'],'excluded':len(old)-folds[16]['eligible_rows'],'reason':'no prior positive-minute evidence; no verified historical roster state'},
            'selection_gws':[10,11,12],'review_gws':[13,14,15,16],'review_status':'retrospective, previously inspected outcomes; not prospective or untouched',
            'stack_weights':dict(zip(models,blend_weights.tolist())),'reliability_weights':dict(zip(models,reliability.tolist())),'noninferiority_margins':MARGINS,
            'folds':folds,'review':agg,'paired_block_bootstrap_illustrative_four_gws':bootstrap,'release':'withhold; retrospective and lacking prospective coverage'}
    print(json.dumps(output,indent=2,allow_nan=False))
if __name__=='__main__':main(sys.argv[1:])
