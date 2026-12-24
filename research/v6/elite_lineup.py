"""Research-only correlated starting XI distribution.

Independent Bernoulli selection conditioned on exactly one keeper and ten
outfield players; selection probabilities are recalculated, not clipped.
No inference about tactical formations beyond position eligibility.
"""
import numpy as np
from elite_minutes import START, summarize

def tables(p,k):
    p=np.asarray(p,float)
    n=len(p)
    if not 0<=k<=n or np.any(~np.isfinite(p)) or np.any((p<0)|(p>1)):
        raise ValueError('Invalid lineup probabilities')
    forward=np.zeros((n+1,k+1));backward=np.zeros_like(forward)
    forward[0,0]=1;backward[n,0]=1
    for i,a in enumerate(p):
        forward[i+1]=forward[i]*(1-a);forward[i+1,1:]+=forward[i,:-1]*a
    for i in range(n-1,-1,-1):
        a=p[i];backward[i]=backward[i+1]*(1-a);backward[i,1:]+=backward[i+1,:-1]*a
    if forward[n,k]<=0: raise ValueError('No feasible lineup in supplied probability support')
    return forward,backward

def marginals(p,k):
    p=np.asarray(p,float);f,b=tables(p,k)
    if k==0:return np.zeros(len(p))
    q=np.array([a*np.dot(f[i,:k],b[i+1,k-1::-1])/f[-1,k] for i,a in enumerate(p)])
    if np.any(q<-1e-9) or np.any(q>1+1e-9) or abs(q.sum()-k)>1e-8: raise ValueError('Lineup normalization failed')
    return np.clip(q,0,1)

def sample(p,k,rng,n):
    p=np.asarray(p,float);_,b=tables(p,k);out=np.zeros((n,len(p)),bool);left=np.full(n,k,int)
    for i,a in enumerate(p):
        valid=left>0;idx=np.flatnonzero(valid);r=left[idx];den=b[i,r]
        if np.any(den<=0):raise ValueError('Unreachable conditional state')
        q=np.clip(a*b[i+1,r-1]/den,0,1)
        choose=idx[rng.random(len(idx))<q];out[choose,i]=True;left[choose]-=1
    if np.any(left):raise ValueError('Infeasible sampled lineup')
    return out

def condition_team(pmfs,positions):
    pmfs=np.asarray(pmfs,float);positions=np.asarray(positions)
    if len(pmfs)!=len(positions) or not set(positions).issubset({1,2,3,4}):raise ValueError('Invalid team roster')
    before=np.array([summarize(p)[1] for p in pmfs]);after=before.copy()
    for mask,k in [(positions==1,1),(positions!=1,10)]:after[mask]=marginals(before[mask],k)
    output=pmfs.copy()
    for i,(a,b) in enumerate(zip(before,after)):
        if a>0:output[i,START==1]*=b/a
        if a<1:output[i,START==0]*=(1-b)/(1-a)
        summarize(output[i])
    return output

def sample_team(pmfs,positions,rng,n):
    before=np.array([summarize(p)[1] for p in pmfs]);positions=np.asarray(positions);out=np.zeros((n,len(positions)),bool)
    for mask,k in [(positions==1,1),(positions!=1,10)]:out[:,mask]=sample(before[mask],k,rng,n)
    if not np.all(out.sum(axis=1)==11) or not np.all(out[:,positions==1].sum(axis=1)==1):raise ValueError('Illegal sampled lineup')
    return out
