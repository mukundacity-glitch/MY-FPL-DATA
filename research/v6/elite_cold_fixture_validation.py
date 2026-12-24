"""Full-fixture cold-participation challenger; GW15 fit, GW16 replay."""
import json,sys
from elite_fixture_validation import *
from elite_cold_start import cohort,empirical_appearance
from elite_minutes_validation import archive_production
from elite_fixture_sim import fixture_simulate,observations,empirical_parameters,rate_model

def evaluate(pre15,pre16,prod16,actual_path,n):
    a=read(pre16,PRE[16]);actual=read(actual_path,ACTUAL);earlier=read(pre15,PRE[15]);p_cold=empirical_appearance(cohort(earlier,actual,15))
    ids,roster,hist,past,pmf,adjusted=build_minutes(a,16);cold=np.array([not any(r['minutes']>0 for _,r in h) for h in hist])
    # Replace the unidentifiable warm-model cold participation marginal with
    # earlier authenticated roster cold posterior. Official zero-chance state
    # remains zero in this candidate. Conditional positive-minute law unchanged.
    for i in np.flatnonzero(cold):
        original=adjusted[i,MINUTES>0].sum()
        if original<=0:continue
        adjusted[i,MINUTES>0]*=p_cold/original;adjusted[i,0]=1-p_cold;summarize(adjusted[i])
    rows,_=observations(a,past,roster);par=empirical_parameters(rows);rates=rate_model(rows,ids,[roster[p]['element_type'] for p in ids])
    prod,_=archive_production(prod16,16,actual);doc=json.loads(gzip.decompress(Path(prod16).read_bytes()))['payload']
    index={p:i for i,p in enumerate(ids)};points=np.zeros((n,len(ids)),np.int16);mn=np.zeros((len(ids),4))
    for f in doc['fixtures']:
        if f['gameweek']!=16:continue
        sides=[f['home_team_id'],f['away_team_id']];players=[p for p in ids if roster[p]['team'] in sides];idx=[index[p] for p in players];pos=[roster[p]['element_type'] for p in players]
        team=[np.array([i for i,p in enumerate(players) if roster[p]['team']==t]) for t in sides]
        sim=fixture_simulate(players,pos,team,adjusted[idx],[f['model_lambda_home'],f['model_lambda_away']],rates,par,n,20261224+16000+f['fixture_id'])
        m=sim['events']['minutes'];points[:,idx]=sim['points'];mn[idx]=np.column_stack((m.mean(axis=0),sim['start'].mean(axis=0),(m>0).mean(axis=0),(m>=60).mean(axis=0)))
        print('GW16 cold fixture',f['fixture_id'],file=sys.stderr,flush=True)
    live={p['id']:p['stats'] for p in actual['live']['16']['elements']};old=np.load('/tmp/elite-sim-16-joint_fixture_chance.npz')
    if old['ids'].tolist()!=ids:raise ValueError('Scenario roster mismatch')
    summary={}
    for label,mask in [('all',np.ones(len(ids),bool)),('warm',~cold),('cold',cold)]:
        ix=np.flatnonzero(mask);y=[live[ids[i]]['total_points'] for i in ix];mt=np.array([[live[ids[i]]['minutes'],live[ids[i]]['starts'],int(live[ids[i]]['minutes']>0),int(live[ids[i]]['minutes']>=60)] for i in ix])
        summary[label]={'rows':len(ix),'production_xpts':errors([prod[ids[i]]['analytical_xpts'] for i in ix],y),'production_xmins':errors([prod[ids[i]]['expected_minutes'] for i in ix],mt[:,0]),
                        'old_fixture_xpts':result_metrics(distributions(old['points'][:,ix]),y),'old_fixture_xmins':score(old['means'][ix],mt),
                        'cold_challenger_xpts':result_metrics(distributions(points[:,ix]),y),'cold_challenger_xmins':score(mn[ix],mt)}
    return {'scope':'GW15 cold posterior trained, GW16 replay only; model created after prior GW16 diagnostics, not independent untouched holdout. No production or frozen GW17 modification.','cold_posterior':p_cold,'sample_count':n,'metrics':summary}
if __name__=='__main__':print(json.dumps(evaluate(*sys.argv[1:5],int(sys.argv[5])),indent=2,allow_nan=False))
