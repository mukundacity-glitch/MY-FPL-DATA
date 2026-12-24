"""Standalone deterministic five-GW research optimizer and paired policy replay.

Not a production advisor. Actual archived predeadline projected points and market
only; future price scenario fixed until next origin, no invented actual prices.
Search is bounded, reports limits; an exact restricted action-space oracle tests
the same state transitions. Chips explicitly supplied by caller.
"""
from collections import Counter
from dataclasses import dataclass
from itertools import combinations,product
from functools import lru_cache
import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import lil_matrix

QUOTAS={1:2,2:5,3:5,4:3}
FORMATIONS=[(1,d,m,f) for d in range(3,6) for m in range(2,6) for f in range(1,4) if d+m+f==10]
CHIPS=('wildcard','free_hit','bench_boost','triple_captain')

@dataclass(frozen=True)
class State:
    holdings:tuple # sorted (pid, purchase_price)
    cash:int
    ft:int
    chips:tuple

@dataclass(frozen=True)
class Action:
    outgoing:tuple=()
    incoming:tuple=()
    chip:str|None=None

def sell_price(buy,now):
    if type(buy)!=int or type(now)!=int or min(buy,now)<1:raise ValueError('Invalid price')
    return now if now<=buy else buy+(now-buy)//2

def legal(ids,market,overflow=False):
    return len(ids)==15 and len(set(ids))==15 and Counter(market[p]['element_type'] for p in ids)==QUOTAS and (overflow or max(Counter(market[p]['team'] for p in ids).values())<=3)

def transition(state,action,market):
    prev=dict(state.holdings);old=set(prev);out=set(action.outgoing);inc=set(action.incoming)
    if not legal(tuple(old),market,overflow=True) or not 0<=state.ft<=5 or state.cash<0:raise ValueError('Invalid initial state')
    if len(out)!=len(action.outgoing) or len(inc)!=len(action.incoming) or not out<=old or inc&old or len(out)!=len(inc) or not inc<=market.keys():raise ValueError('Invalid net batch')
    if action.chip is not None and action.chip not in state.chips:raise ValueError('Unavailable chip')
    if action.chip not in CHIPS and action.chip is not None:raise ValueError('Unknown chip')
    ids=tuple(sorted(old-out|inc))
    if not legal(ids,market,overflow=not out):raise ValueError('Illegal post-transfer squad')
    cash=state.cash+sum(sell_price(prev[p],market[p]['now_cost']) for p in out)-sum(market[p]['now_cost'] for p in inc)
    if cash<0:raise ValueError('Insufficient cash')
    hits=0 if action.chip in ('wildcard','free_hit') else 4*max(0,len(out)-state.ft)
    ft=state.ft if action.chip in ('wildcard','free_hit') else min(5,max(0,state.ft-len(out))+1)
    chips=tuple(c for c in state.chips if c!=action.chip)
    h=tuple((p,prev[p] if p in prev else market[p]['now_cost']) for p in ids)
    return (State(state.holdings,state.cash,ft,chips) if action.chip=='free_hit' else State(h,cash,ft,chips)),ids,hits

def choose_lineup(ids,values,market,chip=None):
    pos={k:sorted((p for p in ids if market[p]['element_type']==k),key=lambda p:(-values[p],p)) for k in QUOTAS}
    best=None
    for formation in FORMATIONS:
        xi=tuple(p for k,n in enumerate(formation,1) for p in pos[k][:n])
        cap,vice=sorted(xi,key=lambda p:(-values[p],p))[:2]
        bench=tuple(sorted(set(ids)-set(xi),key=lambda p:(market[p]['element_type']!=1,-values[p],p)))
        base=sum(values[p] for p in (ids if chip=='bench_boost' else xi))+(2 if chip=='triple_captain' else 1)*values[cap]
        row=(float(base),tuple(sorted(xi)),cap,vice,bench)
        if best is None or row>best:best=row
    return best

def draft_milp(players,market,values,budget,*,existing=None,bench_boost=False,time_limit=2.):
    """Joint legal squad, XI and captain MILP for a supplied value vector.
    Effective purchase cost of an owned player is the sale value foregone.
    This is a one-vector candidate generator, not a full horizon optimum.
    """
    ids=tuple(players);n=len(ids);existing=existing or {};x=np.array([values[p] for p in ids]);price=np.array([sell_price(existing[p],market[p]['now_cost']) if p in existing else market[p]['now_cost'] for p in ids])
    teams=sorted({market[p]['team'] for p in ids});rows=[];lo=[];hi=[]
    def row(indices,weights,a,b):rows.append((indices,weights));lo.append(a);hi.append(b)
    for k,q in QUOTAS.items():
        j=[i for i,p in enumerate(ids) if market[p]['element_type']==k];row(j,[1]*len(j),q,q)
        row([n+i for i in j],[1]*len(j),{1:1,2:3,3:2,4:1}[k],{1:1,2:5,3:5,4:3}[k])
    for t in teams:
        j=[i for i,p in enumerate(ids) if market[p]['team']==t];row(j,[1]*len(j),0,3)
    row(list(range(n)),price.tolist(),0,budget);row(list(range(n,2*n)),[1]*n,11,11);row(list(range(2*n,3*n)),[1]*n,1,1)
    for i in range(n):row([n+i,i],[1,-1],-np.inf,0);row([2*n+i,n+i],[1,-1],-np.inf,0)
    A=lil_matrix((len(rows),3*n))
    for j,(ss,ww) in enumerate(rows):A[j,ss]=ww
    obj=-np.concatenate((x if bench_boost else np.zeros(n),np.zeros(n) if bench_boost else x,x))
    r=milp(obj,integrality=np.ones(3*n),bounds=Bounds(0,1),constraints=LinearConstraint(A.tocsr(),lo,hi),options={'time_limit':time_limit})
    if r.x is None:return None,{'status':int(r.status),'gap':None}
    squad=tuple(ids[i] for i in range(n) if r.x[i]>.5)
    if not legal(squad,market) or sum(price[i] for i,p in enumerate(ids) if p in squad)>budget:raise ValueError('MILP returned invalid squad')
    return squad,{'status':int(r.status),'gap':float(r.mip_gap) if np.isfinite(r.mip_gap) else None}

def optimize(initial,market,weeks,forecasts,*,beam_width=20,decay=.9,restricted_actions=None,chip_candidates=True,force_first_roll=False):
    """Beam over whole-squad actions, retain legal roll and optional hits.
    Future price is an explicit fixed-current-price scenario, FTs carried.
    Only max 3 ordinary transfers per GW, top positional candidate pool plus
    cheapest alternatives, bounded complete batches; no claim global optimum.
    Exact restricted oracle: beam_width=None and supplied explicit actions.
    """
    if not 1<=len(weeks)<=10 or weeks!=list(range(weeks[0],weeks[-1]+1)) or weeks[-1]>19 or weeks[0]<2:raise ValueError('This research planner covers only pre-midseason-reset contiguous GWs')
    if not 0<decay<=1:raise ValueError('Invalid decay')
    players=sorted(set(market).intersection(*(forecasts[g].keys() for g in weeks)))
    if not set(dict(initial.holdings))<=set(players):raise ValueError('Missing forecast for owned player')
    # Fixed positional candidates at each time based only on remaining forecasts.
    horizon={g:{p:sum(decay**(w-g)*forecasts[w][p] for w in weeks if w>=g) for p in players} for g in weeks}
    pools={g:{k:tuple(dict.fromkeys(sorted((p for p in players if market[p]['element_type']==k),key=lambda p:(-v[p],p))[:6]+sorted((p for p in players if market[p]['element_type']==k),key=lambda p:(market[p]['now_cost'],p))[:2])) for k in QUOTAS} for g,v in horizon.items()}
    # Same independent candidate MILP budget/prices for all states with equal
    # liquidation value. Newly bought prices fixed within this planning scenario.
    @lru_cache(maxsize=None)
    def chip_draft(g,kind,holdings,cash):
        h=dict(holdings);budget=cash+sum(sell_price(v,market[p]['now_cost']) for p,v in h.items())
        val=forecasts[g] if kind=='free_hit' else horizon[g]
        # Retained ownership prices affect total cost; restrict candidate pool to
        # 15 best/position plus 4 cheapest/position and all already-owned.
        candidate=set(h)
        for k in QUOTAS:
            avail=[p for p in players if market[p]['element_type']==k]
            candidate.update(sorted(avail,key=lambda p:(-val[p],p))[:15]);candidate.update(sorted(avail,key=lambda p:(market[p]['now_cost'],p))[:4])
        return draft_milp(sorted(candidate),market,val,budget,existing=h,time_limit=.4)
    counters=Counter();draft_status=Counter()
    def actions(state,g):
        if restricted_actions is not None:return restricted_actions[g]
        holding=dict(state.holdings);old=set(holding);rank=horizon[g];ret=[Action()]
        pairs=[]
        for o in sorted(old):
            for i in pools[g][market[o]['element_type']]:
                if i not in old:pairs.append((rank[i]-rank[o],o,i))
        # Rank atomic combinations by individual gross gain; verify final legality
        # and net combined budget, including funding combos.
        pairs.sort(reverse=True)
        ret.extend(Action((o,),(i,)) for _,o,i in pairs)
        for n,subset in ((2,pairs[:16]),(3,pairs[:9])):
            for group in combinations(subset,n):
                outs=tuple(sorted(x[1] for x in group));ins=tuple(sorted(x[2] for x in group))
                if len(set(outs))==n and len(set(ins))==n:ret.append(Action(outs,ins))
        uniq=list(dict.fromkeys(ret))
        for chip in ('bench_boost','triple_captain'):
            if chip in state.chips:uniq.extend(Action(a.outgoing,a.incoming,chip) for a in ret)
        if chip_candidates:
            for chip in ('wildcard','free_hit'):
                if chip not in state.chips:continue
                squad,status=chip_draft(g,chip,state.holdings,state.cash);draft_status[(chip,status['status'])]+=1
                if squad is not None:uniq.append(Action(tuple(sorted(old-set(squad))),tuple(sorted(set(squad)-old)),chip))
        return uniq
    @lru_cache(maxsize=None)
    def lineup(ids,g,chip):return choose_lineup(ids,forecasts[g],market,chip)
    # preserve roll baseline separately at every week; no artificial price/FT penalties
    beam={initial:(0.,[])};first_alternatives={}
    for step,g in enumerate(weeks):
        nxt={}
        for state,(value,path) in beam.items():
            for act in ([Action()] if force_first_roll and step==0 else actions(state,g)):
                counters['considered']+=1
                try:new,ids,hits=transition(state,act,market)
                except ValueError:counters['illegal']+=1;continue
                counters['legal']+=1
                mean,xi,cap,vice,bench=lineup(ids,g,act.chip)
                val=value+decay**step*(mean-hits)
                row={'gw':g,'out':act.outgoing,'in':act.incoming,'chip':act.chip,'hits':hits,'xp':mean,'xi':xi,'cap':cap,'vice':vice,'bench':bench,'ft_after':new.ft,'bank_after':new.cash,'squad':ids}
                key=new
                if key not in nxt or val>nxt[key][0]:nxt[key]=(val,path+[row])
        if not nxt:raise ValueError('No legal successor')
        ordered=sorted(nxt.items(),key=lambda t:-t[1][0])
        counters['pruned']+=max(0,len(ordered)-beam_width) if beam_width is not None else 0
        beam=dict(ordered if beam_width is None else ordered[:beam_width])
    best=max(beam.values(),key=lambda x:x[0])
    # No-transfer baseline with same no-chip assumption, explicitly not a claim
    # of the optimal roll policy (separate constrained-first-roll search below).
    baseline=0.;st=initial
    for t,g in enumerate(weeks):
        st,ids,hits=transition(st,Action(),market);baseline+=decay**t*choose_lineup(ids,forecasts[g],market)[0]
    return {'ev':best[0],'plan':best[1],'always_roll_no_chip_ev':baseline,'delta_vs_always_roll':best[0]-baseline,'search':dict(counters),'chip_milp_status':{str(k):v for k,v in draft_status.items()},'scope':'bounded deterministic research' if beam_width is not None else 'exact supplied action set'}
