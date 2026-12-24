"""Independent chronological regularized team goal models, no market access.
Fit attack/defence and home intercept; compare independent Poisson and learned
nonnegative shared bivariate Poisson component. No production use.
"""
from hashlib import sha256
from pathlib import Path
import gzip,json,sys
from datetime import datetime,timedelta
import numpy as np
from scipy.optimize import minimize
from scipy.special import gammaln
from scipy.stats import poisson
from elite_minutes_validation import archive_production,errors
from elite_fixture_validation import ACTUAL,read

def rows(archive):
    events={r['id']:datetime.fromisoformat(r['deadline_time']) for r in archive['bootstrap']['events']}
    fixtures=[f for f in archive['fixtures'] if isinstance(f['event'],int) and f['event']<=archive['through_gameweek'] and f['finished'] and f['team_h_score'] is not None and f['team_a_score'] is not None]
    if len({f['id'] for f in fixtures})!=len(fixtures):raise ValueError('Duplicate fixture ID')
    return events,fixtures

def earlier(fixtures,deadline,gw):
    return [f for f in fixtures if f['event']<gw and datetime.fromisoformat(f['kickoff_time'])+timedelta(hours=6)<=deadline]

def matrix(fixtures,teams,include_outcomes=True):
    index={t:i for i,t in enumerate(teams)};n=len(teams);X=np.zeros((2*len(fixtures),2+2*n));y=[]
    for i,f in enumerate(fixtures):
        for k,(a,b,home,side) in enumerate([(f['team_h'],f['team_a'],1,'h'),(f['team_a'],f['team_h'],0,'a')]):
            r=2*i+k;X[r,0]=1;X[r,1]=home;X[r,2+index[a]]=1;X[r,2+n+index[b]]=1
            if include_outcomes:y.append(f["team_"+side+"_score"])
    return X,np.array(y)

def fit_predict(train,target,teams,gw,alpha,half_life):
    X,y=matrix(train,teams);Z,_=matrix(target,teams,include_outcomes=False);n=X.shape[1]
    w=np.repeat([2**(-(gw-1-f['event'])/half_life) if half_life is not None else 1. for f in train],2)
    reg=np.r_[0.,0.,np.full(n-2,alpha)]
    def objective(beta):
        z=X@beta;l=np.exp(np.clip(z,-12,12))
        return np.sum(w*(l-y*z))+.5*np.sum(reg*beta**2),X.T@(w*(l-y))+reg*beta
    guess=np.zeros(n);guess[0]=np.log(max(.1,y.mean()))
    fit=minimize(objective,guess,jac=True,method='L-BFGS-B',bounds=[(-6,6)]*n,options={'maxiter':300,'ftol':1e-12})
    if not fit.success:raise ValueError('Team model failed to converge: '+fit.message)
    mean=np.exp(Z@fit.x).reshape(-1,2)
    if not np.all(np.isfinite(mean)) or np.any(mean<=0):raise ValueError('Nonfinite team intensity')
    return mean

def independent_score(mu,y):
    mu=np.asarray(mu);y=np.asarray(y)
    return float(np.sum(mu-y*np.log(mu)+gammaln(y+1)))

def joint_pmf(mu,shared):
    a,b=mu;c=min(float(shared),float(a),float(b));a-=c;b-=c
    # Sufficient tail cutoff for <1e-10 omitted mass; exact same marginal means.
    n=max(15,int(poisson.ppf(1-1e-12,max(mu)))+2)
    support=np.arange(n+1);joint=np.zeros((n+1,n+1))
    for k in support:
        if k>n:break
        p=poisson.pmf(k,c);aa=poisson.pmf(support[:n-k+1],a);bb=poisson.pmf(support[:n-k+1],b)
        joint[k:,k:]+=p*np.outer(aa,bb)
    if not 1-2e-9<=joint.sum()<=1+1e-9:raise ValueError('Goal mass truncation')
    return joint/joint.sum()

def measure(mu,y,shared=None):
    probs=[];nll=[];brier=[];cs=[];res=[]
    if shared is None:shared=np.zeros(len(mu))
    for m,a,c in zip(mu,y,shared):
        p=joint_pmf(m,c);nll.append(-np.log(max(1e-15,p[a[0],a[1]] if max(a)<len(p) else 0)))
        w,d,l=np.tril(p,-1).sum(),np.trace(p),np.triu(p,1).sum()
        true=np.array([a[0]>a[1],a[0]==a[1],a[0]<a[1]],float);brier.append(np.sum((np.array([w,d,l])-true)**2))
        cs.extend([(p[:,0].sum()-(a[1]==0))**2,(p[0,:].sum()-(a[0]==0))**2])
    return {'matches':len(mu),'goal_error':errors(mu.ravel(),y.ravel()),'scoreline_logloss':float(np.mean(nll)),'wdl_brier_multiclass':float(np.mean(brier)),'cs_brier':float(np.mean(cs))}

def evaluate(actual,prod15,prod16):
    a=read(actual,ACTUAL);events,fixtures=rows(a);teams=sorted({f[k] for f in fixtures for k in ('team_h','team_a')})
    grid=[(alpha,half) for alpha in (1.,4.,10.) for half in (3.,6.,None)]
    forecasts={};targets={}
    for gw in range(4,17):
        train=earlier(fixtures,events[gw],gw);target=[f for f in fixtures if f['event']==gw]
        if len(target)!=10 or not train:raise ValueError('Incomplete fold')
        y=np.array([[f['team_h_score'],f['team_a_score']] for f in target])
        # Home-away mean pooled only from earlier fixtures.
        base=np.tile([np.mean([f['team_h_score'] for f in train]),np.mean([f['team_a_score'] for f in train])],(len(target),1))
        forecasts[gw]={'baseline':base,**{str(k):fit_predict(train,target,teams,gw,*k) for k in grid}}
        targets[gw]=(target,y)
    def selection(k):return np.mean([independent_score(m,o) for g in range(4,10) for m,o in zip(forecasts[g][str(k)],targets[g][1])])
    selected=min(grid,key=selection);label=str(selected);review=list(range(10,17));per={}
    mu=[];y=[];base=[];c=[]
    for gw in review:
        # Estimate shared component strictly from earlier rolling-origin residual pairs.
        residual=np.concatenate([targets[w][1]-forecasts[w][label] for w in range(4,gw)])
        covariance=float(np.cov(residual.T,ddof=1)[0,1]);shared=max(0.,covariance)
        m=forecasts[gw][label];o=targets[gw][1];cc=np.minimum(shared,np.min(m,axis=1))
        per[gw]={'selected_model':measure(m,o),'shared_model':measure(m,o,cc),'earlier_residual_covariance':covariance,'shared_rate':shared}
        mu.extend(m);y.extend(o);base.extend(forecasts[gw]['baseline']);c.extend(cc)
    comparison={}
    for gw,path in [(15,prod15),(16,prod16)]:
        archive_production(path,gw,a)
        doc=json.loads(gzip.decompress(Path(path).read_bytes()))['payload'];prod={f['fixture_id']:f for f in doc['fixtures'] if f['gameweek']==gw}
        t,o=targets[gw];selectedmu=np.array([[prod[f['id']]['model_lambda_home'],prod[f['id']]['model_lambda_away']] for f in t])
        comparison[gw]={'production_independent_from_archived_lambdas':measure(selectedmu,o),'challenger':per[gw]['selected_model'],'challenger_bivariate':per[gw]['shared_model']}
    return {'scope':'current season retrospective only, previous seasons not authenticated point-in-time; no market input or promotion','selection_gws':[4,9],'review_gws':[10,16],
            'grid_selection_logloss':{str(k):float(selection(k)) for k in grid},'selected':str(selected),'review':{'league_pooled':measure(np.array(base),np.array(y)),'dynamic_poisson':measure(np.array(mu),np.array(y)),'bivariate':measure(np.array(mu),np.array(y),np.array(c))},'folds':per,'two_archive_comparison':comparison}
if __name__=='__main__':print(json.dumps(evaluate(*sys.argv[1:]),indent=2,allow_nan=False))
