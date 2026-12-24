"""One explicitly retrospective complete-team GW16 lineup experiment."""
from collections import Counter,defaultdict
import json,sys
import numpy as np
from elite_minutes import *
from elite_lineup import *
from joint_minutes_validation import PRIOR,ACTUAL,read
from rolling_probability_baseline import load_rounds
from start_probability_validation import prior_rounds_at_origin
from elite_minutes_validation import eligible,score

def evaluate(prior_path,actual_path):
    raw,archive=read(prior_path,PRIOR);_,actual=read(actual_path,ACTUAL);rounds=load_rounds(raw,PRIOR);past=prior_rounds_at_origin(archive,16)
    roster={p['id']:p for p in archive['bootstrap']['elements']}
    settled_roster={p['id']:p for p in actual['bootstrap']['elements']}
    outcomes={p['id']:p['stats'] for p in actual['live']['16']['elements']}
    if set(roster)-outcomes.keys() or any(roster[p]['code']!=settled_roster[p]['code'] or roster[p]['team']!=settled_roster[p]['team'] for p in roster):
        raise ValueError('Player identity unavailable')
    known=eligible(rounds,past); hist=defaultdict(list)
    for g in past:
        for p,r in rounds[g].items():hist[p].append((g,r))
    if set(roster)-hist.keys():raise ValueError('No recorded prior observation; cold-start missingness withheld')
    X=[];Y=[]
    for gw in range(3,16):
        prev=eligible(rounds,prior_rounds_at_origin(archive,gw))
        for p in sorted(prev.keys()&rounds[gw].keys()):
            X.append(features(prev[p],gw));Y.append(outcome(rounds[gw][p]))
    X=np.array(X);Y=np.array(Y)
    ids=sorted(roster);hh=[hist[p] for p in ids];z=np.array([features(h,16) for h in hh]);pool=np.bincount(Y,minlength=len(STATES)).astype(float)+.01;pool/=pool.sum()
    w=np.array([weighted_counts(h,16)+.5*pool for h in hh])
    # Previously-unplayed players are extrapolation, not roster-aware training.
    c=conditional_fit(X,Y,'logistic')(z)
    pmf=np.array([complete(a,b) for a,b in zip(c,w)])
    after=np.zeros_like(pmf);rng=np.random.default_rng(20261224);maxerr={n:0. for n in [1000,5000,20000]}
    teams={}
    for tid in sorted({p['team'] for p in roster.values()}):
        ix=[i for i,p in enumerate(ids) if roster[p]['team']==tid];pos=[roster[ids[i]]['element_type'] for i in ix]
        q=condition_team(pmf[ix],pos);after[ix]=q;target=np.array([summarize(v)[1] for v in q])
        sims=sample_team(pmf[ix],pos,rng,20000)
        for n in maxerr:maxerr[n]=max(maxerr[n],float(np.max(abs(sims[:n].mean(axis=0)-target))))
        teams[tid]={'roster_size':len(ix),'expected_starters_before':float(sum(summarize(pmf[i])[1] for i in ix)),'expected_starters_after':float(sum(target)),
                    'actual_starters':sum(outcomes[ids[i]]['starts'] for i in ix),
                    'actual_starting_keepers':sum(outcomes[ids[i]]['starts'] for i in ix if roster[ids[i]]['element_type']==1)}
    truth=np.array([[outcomes[p]['minutes'],outcomes[p]['starts'],int(outcomes[p]['minutes']>0),int(outcomes[p]['minutes']>=60)] for p in ids])
    warm=np.array([p in known for p in ids]);cold=~warm
    report={'scope':'retrospective complete predeadline GW16 roster only; no actual lineup in conditioning',
            'coverage':{'all':len(ids),'warm':int(warm.sum()),'cold_no_prior_play':int(cold.sum()),'cold_actual_appearances':int(truth[cold,2].sum()),'cold_actual_starts':int(truth[cold,1].sum()),'cold_status':dict(Counter(roster[p]['status'] for p in ids if p not in known))},
            'maximum_marginal_sampling_error_by_n':maxerr,'teams':teams,'scores':{}}
    for label,mask in [('all',np.ones(len(ids),bool)),('warm',warm),('cold',cold)]:
        report['scores'][label]={key:score(np.array([summarize(v) for v in arr[mask]]),truth[mask],arr[mask]) for key,arr in [('independent',pmf),('conditional_XI',after)]}
    return report
if __name__=='__main__':print(json.dumps(evaluate(*sys.argv[1:]),indent=2,allow_nan=False))
