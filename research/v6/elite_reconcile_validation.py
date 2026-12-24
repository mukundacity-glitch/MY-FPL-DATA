"""Additional soft mean reconciliation challenger; selection GW10–12 only.

No live output or production import. Prior review outcomes have already been
inspected, so the review is retrospective and further prospective evidence is mandatory.
"""
from collections import defaultdict
import json,sys
import numpy as np
from elite_minutes import *
from elite_minutes_validation import eligible,score,metric_loss
from joint_minutes_validation import PRIOR,BEFORE,ACTUAL,read
from rolling_probability_baseline import load_rounds
from start_probability_validation import prior_rounds_at_origin
from vortex_math._core.player import xmins_estimate,_appearance_components
from vortex_math._core.start_probability import candidate_start_probability

def reconcile(pmf, target_mean, weight):
    """KL-nearest distribution to the logistic PMF with softly blended mean.

    The independently estimated expected minutes are not forced to remain at
    the incumbent's value. Select strength exclusively on earlier folds.
    """
    p=np.asarray(pmf,float);base=summarize(p)[0]
    if not 0<=target_mean<=90 or not 0<=weight<=1:raise ValueError('Invalid mean blend')
    target=base*(1-weight)+weight*target_mean
    if weight==0:return p.copy()
    if target<=1e-10 or 90-target<=1e-10:
        mask=MINUTES==(0 if target<45 else 90)
        q=p*mask
        if q.sum()==0:raise ValueError('Target mean outside support')
        return q/q.sum()
    support=p>0;m=MINUTES[support];logp=np.log(p[support])
    if not m.min()<=target<=m.max():raise ValueError('Target mean outside support')
    def tilted(x):
        logits=logp+x*m;z=np.exp(logits-logits.max());return z/z.sum()
    lo,hi=-1.,1.
    for _ in range(20):
        if tilted(lo)@m<=target<=tilted(hi)@m:break
        lo*=2;hi*=2
    else:raise ValueError('Unbracketed mean')
    for _ in range(50):
        mid=(lo+hi)/2
        if tilted(mid)@m<target:lo=mid
        else:hi=mid
    q=np.zeros_like(p);q[support]=tilted((lo+hi)/2)
    if abs(summarize(q)[0]-target)>1e-7:raise ValueError('Mean reconciliation failed')
    return q

def evaluate(paths):
    prior,fore,actual=paths
    raw,archive=read(prior,PRIOR);_,f=read(fore,BEFORE);_,settled=read(actual,ACTUAL)
    rounds=load_rounds(raw,PRIOR);rounds[16]={p['id']:p['stats'] for p in settled['live']['16']['elements']};old={r['player_id']:r for r in f['players']}
    samples={}
    for gw in range(3,16):
        hist=eligible(rounds,prior_rounds_at_origin(archive,gw));ids=sorted(hist.keys()&rounds[gw].keys())
        samples[gw]=(np.array([features(hist[p],gw) for p in ids]),np.array([outcome(rounds[gw][p]) for p in ids]))
    grid=(0.,.2,.4,.6,.8,1.);data={}
    for gw in range(10,17):
        past=prior_rounds_at_origin(archive,gw);hist=eligible(rounds,past);ids=sorted(hist.keys()&rounds[gw].keys()&(old.keys() if gw==16 else hist.keys()))
        X=np.concatenate([samples[w][0] for w in past if w in samples]);Y=np.concatenate([samples[w][1] for w in past if w in samples])
        h=[hist[p] for p in ids];yrows=[rounds[gw][p] for p in ids]
        truth=np.array([[r['minutes'],r['starts'],int(r['minutes']>0),int(r['minutes']>=60)] for r in yrows])
        xmins=np.array([old[p]['xmins'] if gw==16 else xmins_estimate({}, {'history':[r for _,r in hist[p]]})[0] for p in ids]);prior_rate=float(np.mean([r['starts'] for hh in h for _,r in hh]))
        incumbent=np.array([[x,candidate_start_probability([(w,bool(r['starts'])) for w,r in hist[p]],target_gameweek=gw,prior_probability=prior_rate,prior_weight=.5,half_life=1.5),
                              *((old[p]['fixtures'][0]['appearance_probability'],old[p]['fixtures'][0]['sixty_probability']) if gw==16 else _appearance_components(x)[1:])] for p,x in zip(ids,xmins)])
        z=np.array([features(a,gw) for a in h]);pool=np.bincount(Y,minlength=len(STATES)).astype(float)+.01;pool/=pool.sum()
        weights=np.array([weighted_counts(a,gw)+.5*pool for a in h]);classes=conditional_fit(X,Y,'logistic')(z)
        pmfs=np.array([complete(c,w) for c,w in zip(classes,weights)])
        candidates={str(w):np.array([reconcile(p,x,w) for p,x in zip(pmfs,xmins)]) for w in grid}
        y=truth;data[gw]={'truth':y,'incumbent':incumbent,'pred':{k:np.array([summarize(p) for p in v]) for k,v in candidates.items()},'pmfs':candidates}
        print('GW',gw,file=sys.stderr,flush=True)
    def merged(gws,key):
        truths=np.concatenate([data[g]['truth'] for g in gws]);p=np.concatenate([data[g]['incumbent'] if key=='incumbent' else data[g]['pred'][key] for g in gws]);return p,truths
    select=[10,11,12];review=[13,14,15,16];bp,by=merged(select,'incumbent');base=score(bp,by)
    train={}
    for w in grid:
        label=str(w);p,y=merged(select,label);s=score(p,y);train[label]={'metrics':s,'loss':float(metric_loss(p,y)),
            'meets_noninferiority':s['minutes_mae']<=base['minutes_mae']+.5 and s['start_brier']<=base['start_brier']+.005 and s['appearance_brier']<=base['appearance_brier']+.005 and s['sixty_brier']<=base['sixty_brier']+.005 and all(s[k+'_logloss']<=base[k+'_logloss']+.01 for k in ('start','appearance','sixty'))}
    qualified=[k for k,v in train.items() if v['meets_noninferiority']]
    picked=min(qualified,key=lambda k:train[k]['loss']) if qualified else min(train,key=lambda k:train[k]['loss'])
    result={}
    for key in ['incumbent']+[str(w) for w in grid]:
        p,y=merged(review,key)
        pmf=np.concatenate([data[g]['pmfs'][key] for g in review]) if key!='incumbent' else None
        result[key]=score(p,y,pmf)
    return {'scope':'retrospective, research only','selection':[10,11,12],'review':[13,14,15,16],'selection_baseline':base,'selection_scores':train,'selected':picked,'selection_passed':bool(qualified),'review_scores':result,'release':'withhold pending prospective and downstream validation'}
if __name__=='__main__':print(json.dumps(evaluate(sys.argv[1:]),indent=2,allow_nan=False))
