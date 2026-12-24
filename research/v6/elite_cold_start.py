"""Cold-start audit using authenticated prior-roster observations.

A Jeffreys-smoothed cohort probability, fit on GW15 only, compared on GW16.
No fabricated roster membership and no changes to frozen GW17 shadow model.
"""
from collections import defaultdict
import json,sys
import numpy as np
from elite_fixture_validation import PRE,ACTUAL,read
from elite_minutes_validation import score

def cohort(pre,actual,gw):
    h=defaultdict(list)
    for g,v in pre['live'].items():
        if int(g)<gw:
            for r in v['elements']:h[r['id']].append(r['stats'])
    roster={r['id']:r for r in pre['bootstrap']['elements']};settled={r['id']:r['stats'] for r in actual['live'][str(gw)]['elements']}
    ids=[p for p in roster if not any(r['minutes']>0 for r in h[p])]
    if any(p not in settled for p in ids):raise ValueError('Missing verified cold outcome')
    return {p:dict(status=roster[p]['status'],chance=roster[p]['chance_of_playing_next_round'],minutes=settled[p]['minutes'],starts=settled[p]['starts']) for p in ids}

def empirical_appearance(training):
    # Jeffreys Beta(.5,.5) posterior; fixed prior, no final-period tuning.
    n=len(training)
    if not n:raise ValueError('Missing earlier roster-based cold observations')
    return (sum(r['minutes']>0 for r in training.values())+.5)/(n+1)

def evaluate(pre15,pre16,actual):
    a=read(actual,ACTUAL);train=cohort(read(pre15,PRE[15]),a,15);test=cohort(read(pre16,PRE[16]),a,16)
    p=empirical_appearance(train);s=np.load('/tmp/elite-sim-16-joint_fixture_chance.npz');ids=s['ids'].tolist();index={i:j for j,i in enumerate(ids)}
    ii=[index[i] for i in test];truth=np.array([r['minutes']>0 for r in test.values()],float);ref=s['means'][ii,2]
    def metric(pred):
        q=np.clip(pred,1e-12,1-1e-12)
        return {'brier':float(np.mean((pred-truth)**2)),'log_loss':float(-np.mean(truth*np.log(q)+(1-truth)*np.log(1-q))),'mean_probability':float(np.mean(pred))}
    return {'scope':'GW15 trained, GW16 retrospective replay; only one independent time block, no promotion and no new prospective model change',
            'training':{'cold':len(train),'played':sum(r['minutes']>0 for r in train.values())},
            'holdout':{'cold':len(test),'played':int(truth.sum())},
            'pooled_posterior':p,'fixture_chance':metric(ref),'pooled_cold_probability':metric(np.full(len(test),p))}
if __name__=='__main__':print(json.dumps(evaluate(*sys.argv[1:]),indent=2,allow_nan=False))
