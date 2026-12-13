"""Personal-budget static squad acquisition using the selected edition xPts.

This is a separate research candidate; it never replaces the original WC/FH
production solver or changes the underlying forecasts.
"""
from math import isfinite, fsum
from .planner import QUOTAS, require, integer, legal, lineup
from ..benchmark.transfer_replay import selling_price


def acquire(state, market, forecasts, *, weeks, solver_seconds=15):
    """Maximize sum of legal weekly XI and standard captain expected points.
    Retained players consume their selling value, incoming players their buy
    price; this is equivalent to the manager's available liquidation budget.
    A feasible incumbent with a solver gap is explicitly not called optimal.
    """
    import numpy as np
    from scipy.optimize import milp, Bounds, LinearConstraint
    from scipy.sparse import coo_matrix

    weeks=tuple(weeks)
    require(1<=len(weeks)<=10 and len(set(weeks))==len(weeks)
            and set(weeks)<=forecasts.keys(), "Invalid acquisition horizon")
    integer(solver_seconds,1,120)
    owned=dict(state["squad"])
    require(len(owned)==15 and len(state["squad"])==15 and
            set(owned)<=market.keys() and legal(tuple(owned),market),
            "Invalid starting squad")
    bank=integer(state["bank_tenths"],0)
    sale={i:selling_price(integer(p,1),integer(market[i]["price_tenths"],1))
          for i,p in owned.items()}
    budget=bank+sum(sale.values())
    ids=sorted(set.intersection(*(set(forecasts[g]) for g in weeks)))
    require(set(ids)<=market.keys() and len(ids)>=15, "Insufficient complete player pool")
    n=len(ids); size=n*(1+2*len(weeks))
    prices=[sale[i] if i in sale else integer(market[i]["price_tenths"],1) for i in ids]
    for i in ids:
        require(market[i]["position"] in QUOTAS, "Invalid position")
        integer(market[i]["team_id"],1)
        require(all(type(forecasts[g][i]) in (int,float) and isfinite(forecasts[g][i])
                    for g in weeks), "Nonfinite forecast")
    rr=[]; cc=[]; vv=[]; lo=[]; hi=[]
    def add(cols, values, low, high):
        k=len(lo); rr.extend([k]*len(cols)); cc.extend(cols); vv.extend(values)
        lo.append(low); hi.append(high)
    def ones(cols, low, high):
        add(cols,[1]*len(cols),low,high)
    for pos,num in QUOTAS.items():
        ones([j for j,i in enumerate(ids) if market[i]["position"]==pos],num,num)
    for club in sorted({market[i]["team_id"] for i in ids}):
        ones([j for j,i in enumerate(ids) if market[i]["team_id"]==club],0,3)
    add(list(range(n)),prices,0,budget)
    cost=np.zeros(size)
    for k,g in enumerate(weeks):
        x=n*(1+2*k); c=x+n
        ones(list(range(x,x+n)),11,11)
        ones(list(range(c,c+n)),1,1)
        for pos,low,high in (("GK",1,1),("DEF",3,5),("MID",2,5),("FWD",1,3)):
            ones([x+j for j,i in enumerate(ids) if market[i]["position"]==pos],low,high)
        for j,i in enumerate(ids):
            add([x+j,j],[1,-1],-np.inf,0)
            add([c+j,x+j],[1,-1],-np.inf,0)
            cost[x+j]=cost[c+j]=-forecasts[g][i]
    a=coo_matrix((vv,(rr,cc)),shape=(len(lo),size)).tocsc()
    result=milp(cost,integrality=np.ones(size),bounds=Bounds(np.zeros(size),np.ones(size)),
                constraints=LinearConstraint(a,lo,hi),
                options={"time_limit":float(solver_seconds),"mip_rel_gap":0.005})
    if result.x is None or result.status not in (0,1):
        return dict(status="no_verified_feasible_incumbent",solver_status=int(result.status))
    require(np.all(np.abs(result.x-np.round(result.x))<=1e-5),"Noninteger solver result")
    squad=[i for j,i in enumerate(ids) if result.x[j]>.5]
    used=sum(prices[j] for j,i in enumerate(ids) if i in squad)
    require(legal(squad,market) and used<=budget,"Solver returned illegal acquisition")
    weekly=[lineup(squad,market,forecasts[g],None) for g in weeks]
    value=fsum(w[0] for w in weekly)
    # A time-limited feasible incumbent may not have its best legal XI yet.
    # Independent lineup enumeration may improve it but must never score less.
    require(value+float(result.fun)>=-1e-4,"Independent XI score below solver")
    gap=getattr(result,"mip_gap",None)
    return dict(status="feasible",squad=squad,budget_tenths=budget,
                liquidation_cost_tenths=used,net_xpts=value,solver_status=int(result.status),
                mip_gap=float(gap) if gap is not None and isfinite(gap) else None,
                proven_optimal=bool(result.status==0 and gap is not None and gap<=1e-9),
                scope="fixed_squad_expected_xi_and_captain_research")
