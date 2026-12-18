"""Retrospective component experiment. No historical injury or price reconstruction."""
from parity import replay, ROOT, metrics, pd
from vortex_math import metrics as v6
from replay import recover, portable_v5, index
import gzip, json, sys
from pathlib import Path
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from statistics import mean

def fold(w):
    x=inputs.copy()
    fs=pre['fixtures']
    fixtures=[{**{k:f[k] for k in ('id','event','team_h','team_a','kickoff_time')},'started':False,'finished':False}
              for f in fs if f['event']==w]
    cutoff=min(pd.Timestamp(f['kickoff_time']) for f in fixtures)-pd.Timedelta(hours=2)
    e=Engine()
    e.teams={t['id']:{'name':t['name'],'short_name':t['short_name']} for t in ref['teams']}
    e.news,e.odds,e.stats,e.snapshot={},{},{},{'summaries':{}}
    e.completed=[f for f in fs if f['event'] in range(1,w)]
    assert all(pd.Timestamp(f['kickoff_time'])<cutoff for f in e.completed)
    e.team_rates=e.rate_teams()
    e.events=[w]
    e.fixtures=defaultdict(list)
    for f in fixtures:
        for side in ('team_h','team_a'):
            e.fixtures[w,f[side]].append((f,side=='team_h'))
    roster=[]
    e.players={}
    for p in inputs['player_rows']:
        pid=p['player_id']
        hist=[dict(live[g][pid]['stats'],round=g) for g in range(1,w) if pid in live[g]]
        if not hist:
            continue
        totals={k:sum(float(s[k]) for s in hist) for k in hist[0] if k!='round'}
        e.snapshot['summaries'][str(pid)]={'history':hist}
        e.players[pid]=dict(totals,id=pid,team=p['team_id'],element_type=['','GK','DEF','MID','FWD'].index(p['position']))
        roster.append(dict(p,minutes=totals['minutes'],starts=totals['starts'],status='a',chance_of_playing_next_round=None,
            price=5,ownership_percent=0,penalties_order=None,direct_freekicks_order=None,corners_and_indirect_freekicks_order=None))
    e.create_player_stats()
    for k in ('team_match_rows','role_rows','player_match_rows'):
        x[k]=[r for r in inputs[k] if pd.Timestamp(r['match_date'])<cutoff]
    x['defcon_rows']=[r for r in x['defcon_rows'] if r['event']<w]
    x['gameweek_rows']=[r for r in x['gameweek_rows'] if r['gameweek']<w]
    from fpl_vortex_core.publishing.current_predictions import roster_context
    x.update(injuries=[],suspensions=[],player_rows=roster,settled_gameweeks=list(range(1,w)),target_gameweek=w,
             fixtures=fixtures,as_of=cutoff.isoformat(),team_context_rows=roster_context(ref['teams'],prior,cutoff.isoformat()))
    result=metrics.calculate(**x)
    v3=result['player_gameweek'].set_index('player_id')
    odds={r['fixture_id']:r for r in result['team_forecasts']['team_probabilities']}
    errors=defaultdict(list)
    for pid,p in e.players.items():
        team=p['team']
        [(f,home)]=e.fixtures[w,team]
        o=odds[f['id']]
        side='home' if home else 'away'
        ctx=dict(attack_fdr=round(o['attack_fdr_'+side]),cs_probability=o[side+'_clean_sheet_probability'])
        m=portable_v5.model.xmins_estimate(p,e.snapshot['summaries'][str(pid)])[0]
        a=portable_v5.model.fixture_projection(p,{}, {},ctx['attack_fdr'],m,home,is_next=True,fixture_context=ctx)
        b=e.player_for_gw(pid,w)
        history=[v6.observation(live[g][pid],g) for g in range(1,w) if pid in live[g]]
        chosen=v6.calculate(player=dict(p,status='a',chance_of_playing_next_round=None),history=history,
               team_fixture=dict(gameweek=w,team_id=team,fixture_id=f['id'],attack_fdr=o['attack_fdr_'+side],
                                 clean_sheet_probability=ctx['cs_probability'],home=home),gameweek=w)
        assert m==chosen['xmins'] and a['xpts']==chosen['xpts']
        enriched=dict(p,**{k:sum(h[k] for h in history) for k in ('yellow_cards','red_cards','defensive_contribution_hits','appearances')})
        full=portable_v5.model.fixture_projection(enriched,{}, {},ctx['attack_fdr'],m,home,is_next=True,fixture_context=ctx)
        if pid not in live[w]:
            continue
        actual=live[w][pid]['stats']
        for name,pts,mins in [('v3',v3.at[pid,'analytical_xpts'],v3.at[pid,'expected_minutes']),
                              ('v46',b.xp,b.minutes),('v6',chosen['xpts'],chosen['xmins']),('with_adjustments',full['xpts'],m)]:
            errors[name+'_points'].append(abs(actual['total_points']-pts))
            errors[name+'_minutes'].append(abs(actual['minutes']-mins))
            for k,delta in [('pts',pts-actual['total_points']),('mins',mins-actual['minutes'])]:
                errors[name+'_'+k+'_bias'].append(delta)
                errors[name+'_'+k+'_mse'].append(delta**2)
                if p['minutes']>=180:
                    errors[name+'_'+k+'_regular'].append(abs(delta))
    regular=len(errors['v3_pts_regular'])
    row=dict(gw=w,regular=regular,n=len(errors['v3_points']),**{k:float(mean(v)) for k,v in errors.items() if v})
    print(w,flush=True)
    return row

if __name__=='__main__':
    Engine,_=recover(sys.argv[1])
    inputs,pre,ref,prior=replay(Path(sys.argv[2]),True)
    live={int(w):index(r['elements']) for w,r in pre['live'].items()}
    live[15]=index(json.load(gzip.open(ROOT/'independent_data/archive/latest.json.gz'))['live']['15']['elements'])
    import multiprocessing
    with ProcessPoolExecutor(4,mp_context=multiprocessing.get_context('fork')) as pool:
        rows=list(pool.map(fold,range(2,16)))
    n=sum(r['n'] for r in rows)
    weighted={}
    for k in rows[-1]:
        if k in ('gw','regular','n'):
            continue
        count='regular' if k.endswith('regular') else 'n'
        weighted[k]=sum(r.get(k,0)*r[count] for r in rows)/sum(r[count] for r in rows)
        if k.endswith('_mse'):
            weighted[k[:-3]+'rmse']=weighted.pop(k)**0.5
    Path(__file__).with_name('rolling.json').write_text(json.dumps(dict(n=n,summary=weighted,folds=rows),indent=2,allow_nan=False)+'\n')
