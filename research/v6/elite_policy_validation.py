"""Two-round realized controlled policy replay; five-GW plans from archived forecasts.
No fabricated future outcomes, no actual manager performance or rank probability.
"""
from collections import Counter
from datetime import datetime
from pathlib import Path
import gzip,json,sys
import numpy as np
from elite_policy import *
from elite_decision_probe import settle
from elite_minutes_validation import archive_production
from elite_fixture_validation import PRE,ACTUAL,read

def forecasts_for(path,archive,gw):
    prod,metadata=archive_production(path,gw,archive)
    d=json.loads(gzip.decompress(Path(path).read_bytes()))['payload']
    out={w:{p['player_id']:p['analytical_xpts'] for p in d['players'] if p['gameweek']==w and p['coverage']=='complete' and p['analytical_xpts'] is not None} for w in range(gw,20)}
    return out,metadata

def action_from(row):return Action(tuple(row['out']),tuple(row['in']),row['chip'])

def scoring(row,market,actual,played):
    cap,vice=row['cap'],row['vice'];eff=cap if played[cap] else vice if played[vice] else None
    cappts=actual[eff] if eff is not None else 0
    if row['chip']=='bench_boost':points=sum(actual[p] for p in row['squad'])+cappts
    else:points=settle((row['xi'],cap,vice,row['bench']),market,actual,played)+(cappts if row['chip']=='triple_captain' else 0)
    return int(points-row['hits'])

def official_outcomes(archive,gw):
    rows={p['id']:p for p in archive['live'][str(gw)]['elements']}
    pts={p:r['stats']['total_points'] for p,r in rows.items()}
    played={p:r['stats']['minutes']>0 or any(s['identifier'] in ('yellow_cards','red_cards') and s['value']>0 for e in r['explain'] for s in e['stats']) for p,r in rows.items()}
    return pts,played

def compare_shared_draws(row,roll,market,scenario):
    ids=scenario['ids'].astype(int);ix={int(p):i for i,p in enumerate(ids)};squad=set(row['squad'])|set(roll['squad'])
    if not squad<=ix.keys():raise ValueError('Missing paired scenario')
    points=scenario['points'];played=scenario['played'];d=[]
    for i in range(len(points)):
        ap={p:int(points[i,ix[p]]) for p in squad};playedp={p:bool(played[i,ix[p]]) for p in squad}
        d.append(scoring(row,market,ap,playedp)-scoring(roll,market,ap,playedp))
    d=np.array(d);return {'scope':'first-GW paired simulated points only, not calibrated multi-GW or rank probabilities','n':len(d),'mean_delta':float(d.mean()),'p_win':float((d>0).mean()),'p_tie':float((d==0).mean()),'p_loss':float((d<0).mean()),'interval80':[float(x) for x in np.quantile(d,[.1,.9])]}

def evaluate(pre15,prod15,pre16,prod16,actual):
    a=read(actual,ACTUAL);markets={};forecasts={};metadata={};scenarios={}
    for gw,p,f in [(15,pre15,prod15),(16,pre16,prod16)]:
        s=read(p,PRE[gw]);markets[gw]={r['id']:r for r in s['bootstrap']['elements']}
        if len(markets[gw])!=len(s['bootstrap']['elements']):raise ValueError('Duplicate market IDs')
        forecasts[gw],metadata[gw]=forecasts_for(f,a,gw)
        scenarios[gw]=np.load(f'/tmp/elite-sim-{gw}-joint_fixture_chance.npz')
    # Construct plausible prior-form squad, no postdeadline forecast/outcome
    # used in draft; purchase prices equal the actual known GW15 market by design.
    s=read(pre15,PRE[15]);market=markets[15];form={p:r['total_points']/14 for p,r in market.items()}
    pool=set.intersection(set(market),*(set(x) for x in forecasts[15].values()))
    squad,receipt=draft_milp(sorted(pool),market,form,1000,bench_boost=False,time_limit=4)
    if squad is None:raise ValueError('No feasible constructed squad')
    state=State(tuple((p,market[p]['now_cost']) for p in squad),1000-sum(market[p]['now_cost'] for p in squad),2,CHIPS)
    initial=state;policies={}
    for policy in ['production','joint_fixture_chance','always_roll']:
        state=initial;realized=0;results=[]
        for gw in (15,16):
            market=markets[gw];f={w:dict(v) for w,v in forecasts[gw].items()}
            if policy=='joint_fixture_chance':
                sc=scenarios[gw];f[gw].update({int(p):float(v) for p,v in zip(sc['ids'],sc['points'].mean(axis=0)) if int(p) in f[gw]})
            weeks=list(range(gw,20))
            if policy=='always_roll':
                # Always roll all weeks, no chip baseline.
                result=optimize(state,market,weeks,f,beam_width=None,restricted_actions={w:[Action()] for w in weeks})
                first_roll=result
            else:
                result=optimize(state,market,weeks,f,beam_width=5)
                # A genuine first-roll alternative may use future FTs and chips.
                first_roll=optimize(state,market,weeks,f,beam_width=5,force_first_roll=True)
            row=result['plan'][0];roll_row=first_roll['plan'][0]
            state,ids,hits=transition(state,action_from(row),market)
            if tuple(ids)!=tuple(row['squad']) or hits!=row['hits']:raise ValueError('Plan state reconciliation failed')
            actual_pts,played=official_outcomes(a,gw);p=scoring(row,market,actual_pts,played)
            rp=scoring(roll_row,market,actual_pts,played);realized+=p
            sim=compare_shared_draws(row,roll_row,market,scenarios[gw])
            results.append({'gw':gw,'plan':result,'first_roll_plan':first_roll,'plan_ev_vs_roll':result['ev']-first_roll['ev'],'realized_pts':p,'realized_roll_pts':rp,'paired_first_gw_scenario':sim})
            print(policy,gw,'first',row['chip'],row['out'],row['in'],'EV',result['ev'],'points',p,file=sys.stderr,flush=True)
        policies[policy]={'realized_net_two_gw':realized,'results':results}
    return {'scope':'One explicitly constructed valid initial squad; two actually settled decisions (GW15–16), forecasts and plans through GW19. No claim full historical backtest. Future market fixed to known origin prices, reoptimized at next real predeadline roster. Only current-round candidate points replaced; future projections remain selected production. No verified rank cohort; rank risk withheld.',
            'initial':{'holdings':initial.holdings,'bank':initial.cash,'ft':initial.ft,'available_chips':initial.chips,'chip_state_basis':'hypothetical first-half availability; not actual manager account'},'draft_solver':receipt,'policies':policies}
if __name__=='__main__':print(json.dumps(evaluate(*sys.argv[1:]),indent=2,allow_nan=False))
