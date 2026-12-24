"""Paired fixture-block diagnostics for frozen retrospective scenario arrays."""
import json,sys
from collections import defaultdict
import numpy as np
from elite_fixture_validation import PRE,ACTUAL,read,result_metrics,distributions
from elite_minutes_validation import archive_production,errors,score

def evaluate(pre15,prod15,pre16,prod16,actual_path):
    actual=read(actual_path,ACTUAL)
    all_blocks=defaultdict(list);folds={}
    for gw,pre,production in ((15,pre15,prod15),(16,pre16,prod16)):
        a=read(pre,PRE[gw]);prod,_=archive_production(production,gw,actual)
        roster={p['id']:p for p in a['bootstrap']['elements']};live={p['id']:p['stats'] for p in actual['live'][str(gw)]['elements']}
        historic=defaultdict(list)
        for w in range(1,gw):
            for r in a['live'][str(w)]['elements']:historic[r['id']].append(r['stats'])
        team_fixture={f[k]:f['id'] for f in a['fixtures'] if f['event']==gw for k in ('team_h','team_a')}
        fold={}
        for label in ('joint_fixture','joint_fixture_chance'):
            s=np.load(f'/tmp/elite-sim-{gw}-{label}.npz');ids=s['ids'].tolist()
            means=s['means'];xp=s['points'].mean(axis=0);truth=np.array([live[p]['total_points'] for p in ids]);mt=np.array([live[p]['minutes'] for p in ids])
            groups=defaultdict(list)
            for i,p in enumerate(ids):
                r=roster[p];cost=r['now_cost'];h=historic[p];rate=sum(v['starts'] for v in h)/len(h) if h else None
                labels=['all','position_'+str(r['element_type']),'price_'+('<=5.0' if cost<=50 else '5.1-7.9' if cost<80 else '>=8.0'),
                        'reported_chance_'+('unknown' if r['chance_of_playing_next_round'] is None else '100' if r['chance_of_playing_next_round']==100 else '<100'),
                        'selection_'+('cold' if not any(v['minutes']>0 for v in h) else 'secure' if rate>=.8 else 'rotation' if rate>=.3 else 'low')]
                for g in labels:groups[g].append(i)
            strata={}
            pp=np.array([prod[p]['analytical_xpts'] for p in ids]);pm=np.array([prod[p]['expected_minutes'] for p in ids])
            for g,ii in groups.items():
                strata[g]={'n':len(ii),'candidate_points':errors(xp[ii],truth[ii]),'production_points':errors(pp[ii],truth[ii]),'candidate_minutes':errors(means[ii,0],mt[ii]),'production_minutes':errors(pm[ii],mt[ii])}
            fold[label]=strata
            # Complete fixture-level blocks, not player-independent bootstrap.
            for fid in sorted(set(team_fixture.values())):
                ix=[i for i,p in enumerate(ids) if team_fixture[roster[p]['team']]==fid]
                d=np.column_stack((abs(xp[ix]-truth[ix])-abs(pp[ix]-truth[ix]),abs(means[ix,0]-mt[ix])-abs(pm[ix]-mt[ix])))
                all_blocks[label].append(d)
        folds[gw]=fold
    rng=np.random.default_rng(20261224);out={}
    for label,blocks in all_blocks.items():
        draws=rng.integers(0,len(blocks),(5000,len(blocks)))
        dist=np.array([np.concatenate([blocks[i] for i in idx]).mean(axis=0) for idx in draws])
        stat=np.concatenate(blocks).mean(axis=0)
        out[label]={'fixture_blocks':len(blocks),'gameweeks':2,'candidate_minus_production':{'xpts_mae':float(stat[0]),'xmins_mae':float(stat[1])},
                    'illustrative_paired_95_ci':{'xpts_mae':np.quantile(dist[:,0],[.025,.975]).tolist(),'xmins_mae':np.quantile(dist[:,1],[.025,.975]).tolist()}}
    return {'scope':'GW15/16 predeadline source and retrospective actuals; only two temporal blocks; fixture bootstrap illustrative, not genuine multi-season independence','strata':folds,'bootstrap':out}
if __name__=='__main__':print(json.dumps(evaluate(*sys.argv[1:]),indent=2,allow_nan=False))
