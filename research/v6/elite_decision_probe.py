"""Single-round controlled FPL XI/captain decision comparison, not actual teams.

Squads sampled before looking at outcomes using known predeadline prices,
positions and club IDs. No fabricated purchase prices, FTs, chips or rank.
"""
from collections import Counter
from itertools import combinations
import json,sys
import numpy as np
from elite_minutes import *
from elite_lineup import condition_team
from elite_minutes_validation import eligible,archive_production
from joint_minutes_validation import PRIOR,BEFORE,ACTUAL,read
from rolling_probability_baseline import load_rounds
from start_probability_validation import prior_rounds_at_origin

def legal_xi(ids,market):
    c=Counter(market[p]['element_type'] for p in ids)
    return len(ids)==11 and c[1]==1 and 3<=c[2]<=5 and 2<=c[3]<=5 and 1<=c[4]<=3

def plan(squad,points,market):
    # Highest analytical XI plus captain; vice is highest remaining xPts;
    # reserves ordered by xPts, keeper independently. No probabilistic autosub claim.
    xi=max((x for x in combinations(squad,11) if legal_xi(x,market)),
           key=lambda x:(sum(points[p] for p in x)+max(points[p] for p in x),x))
    ranked=sorted(xi,key=lambda p:(-points[p],p))
    bench=sorted(set(squad)-set(xi),key=lambda p:(market[p]['element_type']!=1,-points[p],p))
    return xi,ranked[0],ranked[1],bench

def settle(plan_result,market,actual,played):
    xi,cap,vice,bench=plan_result;xi=list(xi)
    keeper=next(p for p in xi if market[p]['element_type']==1)
    reserve=next(p for p in bench if market[p]['element_type']==1)
    if not played[keeper] and played[reserve]:xi[xi.index(keeper)]=reserve
    active=[p for p in bench if market[p]['element_type']!=1 and played[p]]
    inactive=[p for p in xi if market[p]['element_type']!=1 and not played[p]]
    possible=[]
    for n in range(min(len(active),len(inactive))+1):
        for ins in combinations(active,n):
            for outs in combinations(inactive,n):
                candidate=tuple(p for p in xi if p not in outs)+ins
                if legal_xi(candidate,market):possible.append((tuple(p in ins for p in active),candidate))
    scoring=max(possible)[1]
    captain=cap if played[cap] else vice if played[vice] else None
    return sum(actual[p] for p in scoring)+(actual[captain] if captain is not None else 0)

def evaluate(paths):
    prior,forecast,settled,production=paths
    raw,a=read(prior,PRIOR);_,f=read(forecast,BEFORE);_,b=read(settled,ACTUAL)
    rounds=load_rounds(raw,PRIOR);past=prior_rounds_at_origin(a,16);h=eligible(rounds,past)
    prod,_=archive_production(production,16,b);old={r['player_id']:r for r in f['players']}
    market={p['id']:p for p in a['bootstrap']['elements']}
    settled_roster={p['id']:p for p in b['bootstrap']['elements']}
    # Match before settlement evaluation, using availability of known forecast roster.
    ids=sorted(h.keys()&market.keys()&prod.keys()&old.keys())
    if any(market[p]['code']!=settled_roster[p]['code'] for p in ids):raise ValueError('Changed player ID')
    trainx=[];trainy=[]
    for gw in range(3,16):
        prev=eligible(rounds,prior_rounds_at_origin(a,gw))
        for p in sorted(prev.keys()&rounds[gw].keys()):
            trainx.append(features(prev[p],gw));trainy.append(outcome(rounds[gw][p]))
    X,Y=np.array(trainx),np.array(trainy);z=np.array([features(h[p],16) for p in ids]);pool=np.bincount(Y,minlength=len(STATES)).astype(float)+.01;pool/=pool.sum()
    w=np.array([weighted_counts(h[p],16)+.5*pool for p in ids]);classes=conditional_fit(X,Y,'logistic')(z)
    probs=np.array([complete(c,v) for c,v in zip(classes,w)])
    groups=point_groups([r for hh in h.values() for _,r in hh])
    estimates={'production':{p:prod[p]['analytical_xpts'] for p in ids},'v6':{p:old[p]['xpts'] for p in ids},
               'logistic_empirical_points':{p:sum(k*v for k,v in points_pmf(pr,h[p],groups).items()) for p,pr in zip(ids,probs)}}
    # 100 distinct budget-limited legal squads. Selection ignores forecasts and outcomes.
    rng=np.random.default_rng(20261224);squads=set();bypos={k:[p for p in ids if market[p]['element_type']==k] for k in range(1,5)}
    for _ in range(10000):
        squad=tuple(sorted(int(x) for k,n in [(1,2),(2,5),(3,5),(4,3)] for x in rng.choice(bypos[k],n,replace=False)))
        if max(Counter(market[p]['team'] for p in squad).values())>3 or sum(market[p]['now_cost'] for p in squad)>1000:continue
        squads.add(squad)
        if len(squads)==100:break
    if len(squads)!=100:raise ValueError('Insufficient controlled squads')
    live={r['id']:r for r in b['live']['16']['elements']}
    actual={p:live[p]['stats']['total_points'] for p in ids}
    played={p:live[p]['stats']['minutes']>0 or any(s['identifier'] in ('yellow_cards','red_cards') and s['value']>0 for e in live[p]['explain'] for s in e['stats']) for p in ids}
    rows=[]
    for squad in sorted(squads):
        oracle=plan(squad,actual,market);best=settle(oracle,market,actual,played)
        row={'squad':squad,'budget_cost_tenths':sum(market[p]['now_cost'] for p in squad),'oracle_pts':best,'models':{}}
        # Oracle uses actual points deliberately, only to measure regret.
        for k,points in estimates.items():
            decision=plan(squad,points,market);realized=settle(decision,market,actual,played)
            row['models'][k]={'xi':decision[0],'captain':decision[1],'vice':decision[2],'bench':decision[3],'realized_points':realized,'regret_vs_hindsight_xi':best-realized,'captain_regret':max(actual[p] for p in squad)-actual[decision[1]]}
        rows.append(row)
    summary={}
    for k in estimates:
        v=[r['models'][k] for r in rows];d=[r['models'][k]['realized_points']-r['models']['production']['realized_points'] for r in rows]
        summary[k]={'mean_realized_points':float(np.mean([r['realized_points'] for r in v])),'mean_regret_vs_hindsight_xi':float(np.mean([r['regret_vs_hindsight_xi'] for r in v])),'mean_captain_regret':float(np.mean([r['captain_regret'] for r in v])),'wins_vs_production':sum(x>0 for x in d),'ties':sum(x==0 for x in d),'losses':sum(x<0 for x in d),'mean_points_vs_production':float(np.mean(d))}
    return {'scope':'100 synthetic legal predeadline-price squads, one historical GW16; correlated outcomes, not 100 independent decisions or real manager squads','outcome':'settled GW16','constraints':'15 players, £100m, positional quotas, max3/club, legal XI, captain/vice and bench autosubs; no hits/chips/transfers claimed','summary':summary,'rows':rows}
if __name__=='__main__':print(json.dumps(evaluate(sys.argv[1:]),indent=2,allow_nan=False))
