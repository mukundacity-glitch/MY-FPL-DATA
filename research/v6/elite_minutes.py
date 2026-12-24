"""Research-only joint forecast challengers. Nothing imports this module in production.

Five mutually exclusive states: no minutes, cameo 1–59, cameo 60–90,
start 1–59, start 60–90. A conditional duration PMF completes the joint law.
The model uses only previously settled, single-fixture observations.
"""
from collections import Counter
from math import isfinite
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier

STATES = tuple([(0, 0)] + [(m, s) for s in range(2) for m in range(1, 91)])
STATE_INDEX = {v:i for i,v in enumerate(STATES)}
MINUTES = np.array([m for m, _ in STATES])
START = np.array([s for _, s in STATES])
CLASS = np.where(MINUTES == 0, 0, 1 + 2*START + (MINUTES >= 60))
MASKS = [CLASS == k for k in range(5)]
FEATURE_NAMES = ('history_count','recent_start','recent_appearance','recent_sixty',
                 'recent_mean','all_start','all_appearance','all_sixty','all_mean',
                 'last_minutes','last_start','mean_start_minutes','mean_cameo_minutes')

def features(history, target):
    if not history or any(w >= target for w, _ in history) or any(a[0]>=b[0] for a,b in zip(history,history[1:])):
        raise ValueError('Missing, unordered, duplicate or future history')
    m=np.array([r['minutes'] for _,r in history],float)
    s=np.array([r['starts'] for _,r in history],float)
    if np.any((m<0)|(m>90)|(m!=np.floor(m))|(s<0)|(s>1)|(s!=np.floor(s))|((m==0)&(s==1))):
        raise ValueError('Invalid single-fixture history')
    a=m>0; l=m>=60
    w=2.**(-np.array([target-1-g for g,_ in history])/1.5)
    return np.array([len(m),*[np.average(v,weights=w) for v in (s,a,l,m/90)],
                       *[np.mean(v) for v in (s,a,l,m/90)],m[-1]/90,s[-1],
                       np.mean(m[s==1])/90 if np.any(s==1) else -1,
                       np.mean(m[(s==0)&a])/90 if np.any((s==0)&a) else -1])

def outcome(row):
    state=(row['minutes'],row['starts'])
    if state not in STATE_INDEX: raise ValueError('Invalid outcome state')
    return STATE_INDEX[state]

def weighted_counts(history,target):
    features(history,target)
    counts=np.zeros(len(STATES))
    for g,r in history: counts[outcome(r)] += 2**(-(target-1-g)/1.5)
    return counts

def summarize(pmf):
    pmf=np.asarray(pmf,float)
    if pmf.shape!=(len(STATES),) or not np.all(np.isfinite(pmf)) or np.any(pmf<0) or abs(pmf.sum()-1)>1e-9:
        raise ValueError('Invalid PMF')
    return np.array([pmf@MINUTES,pmf@START,pmf@(MINUTES>0),pmf@(MINUTES>=60)])

def class_probs(pmf):
    return np.array([pmf[mask].sum() for mask in MASKS])

def complete(classes, weights):
    """Conditional duration distribution, with pooled historical support."""
    classes=np.asarray(classes)
    if classes.shape!=(5,) or np.any(classes<0) or not np.isclose(classes.sum(),1):
        raise ValueError('Invalid class mass')
    p=np.zeros(len(STATES))
    for k,mask in enumerate(MASKS):
        mass=weights[mask]
        if mass.sum()<=0 and classes[k]>0: raise ValueError('Unsupported duration class')
        if mass.sum()>0:p[mask]=classes[k]*mass/mass.sum()
    summarize(p)
    return p

def fit_binary(x,y,kind):
    y=np.asarray(y)
    if len(set(y))<2: return lambda a: np.full(len(a),(y.sum()+.5)/(len(y)+1))
    if kind=='logistic': model=LogisticRegression(C=1,max_iter=500)
    else: model=HistGradientBoostingClassifier(max_iter=60,max_leaf_nodes=7,min_samples_leaf=30,l2_regularization=2,random_state=42)
    model.fit(x,y)
    return lambda a:model.predict_proba(a)[:,1]

def conditional_fit(x,y,kind):
    """Participation, start given participation, 60 given start/cameo."""
    c=CLASS[y]; a=c>0; s=c>=3
    fa=fit_binary(x,a,kind)
    fs=fit_binary(x[a],s[a],kind)
    fls=fit_binary(x[s],c[s]==4,kind)
    flc=fit_binary(x[a&~s],c[a&~s]==2,kind)
    def predict(z):
        pa,ps,ls,lc=fa(z),fs(z),fls(z),flc(z)
        return np.column_stack((1-pa,pa*(1-ps)*(1-lc),pa*(1-ps)*lc,pa*ps*(1-ls),pa*ps*ls))
    return predict

def hierarchy_fit(counts, pool):
    """Empirical Bayes Dirichlet partial pooling; fixed prior concentration."""
    return (counts+2*pool)/(counts.sum()+2)

def discrete_hazard_fit(x, y):
    """Conditional discrete-time duration survival, with 15-minute bins.

    Each positive-duration observation contributes at-risk intervals until its
    observed exit; final interval is absorbing. No off-pitch rows enter risk sets.
    """
    edges=np.array([1,15,30,45,60,75,90,91])
    m=MINUTES[y]; s=START[y]; occupied=m>0
    fa=fit_binary(x,occupied,'logistic')
    fs=fit_binary(x[occupied],s[occupied],'logistic')
    rows=[]; events=[]
    for j in range(len(edges)-1):
        ix=occupied&(m>=edges[j]); rows.append(np.column_stack((x[ix],s[ix],np.full(sum(ix),j))))
        events.extend(m[ix]<edges[j+1])
    hazard=fit_binary(np.concatenate(rows),events,'logistic')
    def pred(z, weights):
        pa=fa(z); ps=fs(z); out=[]
        for i,feat in enumerate(z):
            pmf=np.zeros(len(STATES));pmf[0]=1-pa[i]
            for start,prob in ((0,pa[i]*(1-ps[i])),(1,pa[i]*ps[i])):
                surv=prob
                augmented=np.column_stack((np.tile(feat,(len(edges)-1,1)),np.full(len(edges)-1,start),np.arange(len(edges)-1)))
                h=hazard(augmented)
                for j in range(len(h)):
                    mask=(START==start)&(MINUTES>=edges[j])&(MINUTES<edges[j+1])
                    mass=surv if j==len(h)-1 else surv*h[j]
                    # Add a tiny nonzero duration-bin prior; training support may be absent.
                    dist=weights[i][mask]+1e-6
                    pmf[mask]=mass*dist/dist.sum();surv-=mass
            summarize(pmf);out.append(pmf)
        return np.array(out)
    return pred

def model_forecasts(train_x, train_y, histories, target, *, features_mask=None):
    """Fit four distribution families plus the original untitled empirical PMF."""
    x=np.array([features(h,target) for h in histories]); counts=np.array([weighted_counts(h,target) for h in histories])
    # Only earlier outcomes contribute to pooled prior. Full support is conservative smoothing.
    pool=np.bincount(train_y,minlength=len(STATES)).astype(float)+.01; pool/=pool.sum()
    weights=counts+.5*pool
    use=np.arange(x.shape[1]) if features_mask is None else np.array(features_mask)
    x, tx=x[:,use],train_x[:,use]
    res={'empirical':weights/weights.sum(axis=1,keepdims=True),
         'hierarchical_eb':np.array([hierarchy_fit(c,pool) for c in counts])}
    for k in ('logistic','boosting'):
        masses=conditional_fit(tx,train_y,k)(x)
        res[k]=np.array([complete(m,w) for m,w in zip(masses,weights)])
    res['hazard']=discrete_hazard_fit(tx,train_y)(x,weights)
    return res

def point_groups(pool_rows):
    groups=[Counter() for _ in range(5)]
    for r in pool_rows: groups[CLASS[outcome(r)]][r["total_points"]]+=1
    return groups

def points_pmf(minutes_pmf, joint_history, groups):
    """Empirical total-point distribution conditional on joint minute classes.

    Uses observed complete totals (all nonlinear official scoring events), not
    an additive xPts repair or invented missing component. Not a fixture-aware
    scoring-event model. Reweighting only is a separate research challenger.
    """
    local=[Counter() for _ in range(5)]
    for _,r in joint_history:local[CLASS[outcome(r)]][r['total_points']]+=1
    out=Counter()
    for mass,g,l in zip(class_probs(minutes_pmf),groups,local):
        if mass==0: continue
        if not g: raise ValueError('Missing conditional point outcome support')
        w=Counter({v:2*n/sum(g.values()) for v,n in g.items()});w.update(l)
        for v,q in w.items():out[v]+=mass*q/sum(w.values())
    return dict(out)
