"""Opt-in correlated fixture simulations; no production integration.

Shared scorelines, goal times and mutually exclusive scoring/assist attribution.
Team lineups have one starting GK, 10 outfield starters and at most five
replacements. The simulated xMins law after lineup adjustment is measured rather
than assumed to equal the input PMF. All scoring uses the canonical rule kernel,
with vectorized parity verified by regression tests.
"""
from collections import defaultdict
from dataclasses import fields
import numpy as np
from sklearn.linear_model import Ridge
from elite_minutes import MINUTES, START, STATES, summarize
from elite_lineup import sample_team
from vortex_math._core.fpl_scoring import FixtureEvents,score_fixture

POSITIONS={1:'GKP',2:'DEF',3:'MID',4:'FWD'}
FEATURES=('minutes','goals_scored','assists','clean_sheets','goals_conceded','saves','penalties_saved','penalties_missed','yellow_cards','red_cards','own_goals','bonus','defensive_contribution')

def observations(archive,past,roster):
    """Official fixture-attested, prior-only membership and BPS. No current club
    assignment used to attribute historical team outcomes."""
    out=[];by_gw={}
    for w in past:
        fs={f['id']:f for f in archive['fixtures'] if f['event']==w and f['finished']}
        if len(fs)!=10 or len({f[k] for f in fs.values() for k in ('team_h','team_a')})!=20:
            raise ValueError('Unallocated or incomplete historical slate')
        evidence={}
        for fid,f in fs.items():
            for s in f['stats']:
                if s['identifier']!='bps':continue
                for side in ('h','a'):
                    team=f['team_'+side]
                    for r in s[side]:
                        if r['element'] in evidence:raise ValueError('Repeated historical fixture player')
                        evidence[r['element']]=(fid,team,r['value'])
        gw={}
        for p in archive['live'][str(w)]['elements']:
            pid=p['id'];r=p['stats'];byex=p['explain']
            if pid not in roster:continue
            base={k:0 for k in FEATURES};point_sum=0
            for ex in byex:
                if ex['fixture'] not in fs:raise ValueError('Unexpected fixture attribution')
                for s in ex['stats']:
                    if s['identifier'] not in base:raise ValueError('Unknown scoring field')
                    base[s['identifier']]+=s['value'];point_sum+=s['points']
            if len(byex)>1:raise ValueError('Multiple matches in single-fixture round')
            pos=roster[pid]['element_type'];actual=r['total_points']
            # An unawarded contribution or conceded-goal count may not appear
            # in explain. Stats are single-fixture only and record the true counts.
            for k in ('goals_conceded','defensive_contribution','saves'):
                base[k]=int(r[k])
            base['minutes']=int(r['minutes'])
            if point_sum!=actual:raise ValueError('Official points/explain disagreement')
            ev=FixtureEvents(**base)
            try:math_points=sum(score_fixture('2026-27',POSITIONS[pos],ev).values())
            except ValueError:math_points=None
            record={'gw':w,'pid':pid,'pos':pos,'start':r['starts'],'xg':float(r['expected_goals']),'xa':float(r['expected_assists']),'actual':actual,'events':base,'math_points':math_points}
            if pid in evidence:
                fid,tid,bps=evidence[pid];record.update(fixture=fid,team=tid,bps=bps)
            elif base['minutes']>0:
                record['bps_missing']=True # withheld from BPS fit; retain observed events
            gw[pid]=record;out.append(record)
        by_gw[w]=gw
    return out,by_gw

def rate_model(rows,ids,positions):
    """Gamma-style partial pooling of count rates over minutes exposure.
    Use player xG/xA as stronger small-sample goal/assist evidence; empirical
    position-level prior exposure equals median positive player exposure,
    estimated from earlier data only. No player-specific hardcoding."""
    per=defaultdict(list);groups=defaultdict(list)
    for r in rows:
        if r['events']['minutes']>0:per[r['pid']].append(r);groups[r['pos']].append(r)
    counts=('xg','xa','saves','defensive_contribution','yellow_cards','own_goals','penalties_missed','penalties_saved')
    def val(r,k):
        if k in ('xg','xa'):return r[k]
        if k=='saves':
            # Historical penalty saves are included in official saves. Estimate
            # other saves separately; add the simulated penalty save once.
            v=r['events']['saves']-r['events']['penalties_saved']
            if v<0:raise ValueError('Penalty saves exceed attributed saves')
            return v
        return r['events'][k]
    priors={}
    for pos,rs in groups.items():
        exposure=sum(r['events']['minutes'] for r in rs)/90
        prior_exp=float(np.median([sum(r['events']['minutes'] for r in rr)/90 for rr in per.values() if rr[0]['pos']==pos]))
        priors[pos]=(prior_exp,{k:sum(val(r,k) for r in rs)/exposure for k in counts})
    result={}
    for pid,pos in zip(ids,positions):
        if pos not in priors:raise ValueError('Missing positional prior')
        e,p=priors[pos];r=per.get(pid,[]);exposure=sum(q['events']['minutes'] for q in r)/90
        result[pid]={k:(sum(val(q,k) for q in r)+p[k]*e)/(exposure+e) for k in counts}
    return result

def bps_features(pos,events):
    m=np.asarray(events['minutes'])
    return np.column_stack([np.asarray(pos)==p for p in range(1,5)]+[m/90,(m>=60).astype(float)]+
            [np.asarray(events[k]) for k in ('goals_scored','assists','clean_sheets','goals_conceded','saves','penalties_saved','penalties_missed','yellow_cards','red_cards','own_goals','defensive_contribution')])

def empirical_parameters(rows):
    played=[r for r in rows if r['events']['minutes']>0 and 'bps' in r]
    es={k:np.array([r['events'][k] for r in played]) for k in FEATURES}
    pos=np.array([r['pos'] for r in played]);x=bps_features(pos,es);y=np.array([r['bps'] for r in played])
    ridge=Ridge(alpha=10).fit(x,y);residual=y-ridge.predict(x);pools={}
    for p in range(1,5):
        for sixty in (False,True):
            pool=residual[(pos==p)&((es['minutes']>=60)==sixty)]
            if not len(pool):raise ValueError('Missing BPS residual position-duration history')
            pools[p,sixty]=pool
    # Fit red-card risk conditional on early starter exits, and 0-min card rates.
    early=[r for r in played if r['start'] and r['events']['minutes']<90]
    red=sum(r['events']['red_cards']>0 for r in early)/len(early)
    zero=[r for r in rows if r['events']['minutes']==0]
    off_card=sum(r['events']['yellow_cards']>0 or r['events']['red_cards']>0 for r in zero)/len(zero)
    g=sum(r['events']['goals_scored']+r['events']['own_goals'] for r in played)
    og=sum(r['events']['own_goals'] for r in played);ass=sum(r['events']['assists'] for r in played)
    # Counts of attributed penalty failures are matched to saved penalties in aggregate,
    # not added to existing scored goals; miss/save rate is rare and empirical.
    missed=sum(r['events']['penalties_missed'] for r in played);saved=sum(r['events']['penalties_saved'] for r in played)
    return {'bps':ridge,'residual':pools,'red_early':red,'off_card':off_card,'own_goal_share':og/g,
            'assist_share':min(1.,ass/g),'penalty_saved_given_miss':min(1.,saved/missed) if missed else 0.}

def vector_score(position,events):
    """Exact vectorized canonical kernel, all point adjustments occur once."""
    p=np.asarray(position);e=events
    goal=np.choose(p-1,[10,6,5,4]);cs=np.choose(p-1,[4,4,1,0])
    thresh=np.choose(p-1,[10**9,10,12,12])
    return ((e['minutes']>0).astype(int)+(e['minutes']>=60).astype(int)+e['goals_scored']*goal+
            3*e['assists']+e['clean_sheets']*cs-(e['goals_conceded']//2)*np.isin(p,[1,2])+
            e['saves']//3+5*e['penalties_saved']-2*e['penalties_missed']-2*e['own_goals']-
            np.where(e['red_cards']>0,0,e['yellow_cards'])-3*e['red_cards']+e['bonus']+
            2*(e['defensive_contribution']>=thresh))

def sample_team_intervals(pmfs,positions,n,rng,red_risk):
    """One GK, ten outfield starters; paired departures and replacements.
    No more than 5 replacements. Simulated early departures beyond available
    substitutions are censored at full time. Early red card leaves no replacement.
    Report resulting minute drift; no claim marginal preservation."""
    pos=np.asarray(positions);start=sample_team(pmfs,pos,rng,n)
    m=len(pos);begin=np.full((n,m),90,dtype=np.int16);end=np.full((n,m),90,dtype=np.int16)
    red=np.zeros((n,m),dtype=np.int8);replacements=np.zeros(n,np.int8)
    for k,p in enumerate(pmfs):
        mask=START==1;weights=p[mask]
        ix=np.flatnonzero(start[:,k]);begin[ix,k]=0
        if len(ix):
            if weights.sum()==0:raise ValueError('Selected impossible starter')
            end[ix,k]=rng.choice(MINUTES[mask],len(ix),p=weights/weights.sum())
    for i in range(n):
        departures=sorted(np.flatnonzero(start[i]&(end[i]<90)),key=lambda k:(end[i,k],k))
        used=set()
        for k in departures:
            # Dismissal before 90; excludes off-pitch/after-replacement red cases.
            if rng.random()<red_risk:red[i,k]=1;continue
            if replacements[i]>=5:end[i,k]=90;continue
            duration=int(90-end[i,k]);candidates=[j for j in range(m) if not start[i,j] and j not in used and (pos[j]==1)==(pos[k]==1)]
            if not candidates:end[i,k]=90;continue
            # Probability mass for a cameo of this duration, with pooled
            # conditional cameo mass as fallback if duration support is absent.
            weights=np.array([pmfs[j][(START==0)&(MINUTES==duration)].sum() for j in candidates])
            if weights.sum()==0:weights=np.array([pmfs[j][(START==0)&(MINUTES>0)].sum() for j in candidates])
            if weights.sum()==0:end[i,k]=90;continue
            j=int(rng.choice(candidates,p=weights/weights.sum()));used.add(j);begin[i,j]=end[i,k];end[i,j]=90;replacements[i]+=1
    if not np.all(start.sum(axis=1)==11) or not np.all(start[:,pos==1].sum(axis=1)==1) or np.any(replacements>5):raise ValueError('Illegal lineup')
    return begin,end,red,start,replacements

def choose_weighted(rng,indices,weights):
    if not len(indices):raise ValueError('No eligible event participant')
    weights=np.asarray(weights,float)
    if weights.sum()<=0:weights=np.ones(len(indices))
    return int(rng.choice(indices,p=weights/weights.sum()))

def fixture_simulate(ids,positions,team_indices,pmfs,lambdas,rates,par,n,seed):
    if n<1 or len(team_indices)!=2 or sorted(i for t in team_indices for i in t)!=list(range(len(ids))):
        raise ValueError('Invalid fixture roster')
    rng=np.random.default_rng(seed);p=np.asarray(positions)
    ns=len(ids);beg=np.empty((n,ns),np.int16);end=beg.copy();start=np.zeros((n,ns),bool);red=np.zeros((n,ns),np.int8)
    subcounts=[]
    for ix in team_indices:
        a,b,c,d,e=sample_team_intervals(pmfs[ix],p[ix],n,rng,par['red_early'])
        beg[:,ix],end[:,ix],red[:,ix],start[:,ix]=a,b,c,d;subcounts.append(e)
    minutes=end-beg
    if np.any(minutes<0) or np.any(minutes>90):raise ValueError('Invalid minutes')
    e={k:np.zeros((n,ns),dtype=np.int16) for k in FEATURES};e['minutes']=minutes;e['red_cards']=red
    rate={k:np.array([rates[pid][k] for pid in ids]) for k in next(iter(rates.values()))}
    goals=rng.poisson(np.asarray(lambdas),size=(n,2))
    for i in range(n):
        for side,ix in enumerate(team_indices):
            opp=team_indices[1-side]
            for t in rng.uniform(0.,90.,int(goals[i,side])):
                att=ix[(beg[i,ix]<=t)&(end[i,ix]>t)]
                de=opp[(beg[i,opp]<=t)&(end[i,opp]>t)]
                # Every shared goal contributes to all active opponents and
                # dismissed players who remain liable for conceded goals.
                accountable=opp[(beg[i,opp]<=t)&((end[i,opp]>t)|(red[i,opp]>0))]
                e['goals_conceded'][i,accountable]+=1
                if rng.random()<par['own_goal_share']:
                    k=choose_weighted(rng,de,rate['own_goals'][de]);e['own_goals'][i,k]+=1;scorer=-1
                else:
                    k=choose_weighted(rng,att,rate['xg'][att]);e['goals_scored'][i,k]+=1;scorer=k
                if rng.random()<par['assist_share']:
                    elig=att[att!=scorer]
                    if len(elig):e['assists'][i,choose_weighted(rng,elig,rate['xa'][elig])]+=1
    # Rare missed penalties, with a single corresponding counted save at most.
    # Use the observed player-attributed miss intensities. The scorer and
    # opposition keeper must share an active interval; no duplication of goals.
    for i in range(n):
        for side,ix in enumerate(team_indices):
            opp=team_indices[1-side]
            for j in ix:
                count=rng.poisson(rate['penalties_missed'][j]*minutes[i,j]/90)
                if not count:continue
                e['penalties_missed'][i,j]+=count
                for _ in range(count):
                    t=rng.uniform(beg[i,j],end[i,j]);gk=opp[(p[opp]==1)&(beg[i,opp]<=t)&(end[i,opp]>t)]
                    if len(gk) and rng.random()<par['penalty_saved_given_miss']:e['penalties_saved'][i,gk[0]]+=1
    e['clean_sheets']=((minutes>=60)&(e['goals_conceded']==0)).astype(np.int16)
    exposure=minutes/90
    e['saves']=rng.poisson(exposure*rate['saves']).astype(np.int16)
    # A penalty save is also a save. Count it once toward save points.
    e['saves'] +=e['penalties_saved']
    e['defensive_contribution']=rng.poisson(exposure*rate['defensive_contribution']).astype(np.int16)
    e['yellow_cards']=(rng.random((n,ns))<1-np.exp(-exposure*rate['yellow_cards'])).astype(np.int16)
    off=(minutes==0)&(rng.random((n,ns))<par['off_card']);e['yellow_cards'][off]=1
    active=minutes>0
    flat={k:v.ravel() for k,v in e.items()};posflat=np.tile(p,n)
    bps=par['bps'].predict(bps_features(posflat,flat)).reshape(n,ns)
    for j,pos in enumerate(p):
        for sixty in (False,True):
            mask=active[:,j]&((minutes[:,j]>=60)==sixty)
            bps[mask,j]+=rng.choice(par['residual'][pos,sixty],int(mask.sum()))
    bps=np.round(bps);bps[~active]=-np.inf
    for i in range(n):
        order=np.sort(bps[i,active[i]])[::-1]
        for j in np.flatnonzero(active[i]):
            rank=int(np.sum(order>bps[i,j]));e['bonus'][i,j]=max(0,3-rank)
    pts=vector_score(p[None,:],e)
    # Per-match score-event conservation and no scorer/assister double count
    # on team totals; scorer and assister chosen from disjoint active IDs.
    for side,ix in enumerate(team_indices):
        opp=team_indices[1-side]
        if not np.all(e['goals_scored'][:,ix].sum(axis=1)+e['own_goals'][:,opp].sum(axis=1)==goals[:,side]):raise ValueError('Goals not conserved')
        if np.any(e['assists'][:,ix].sum(axis=1)>goals[:,side]):raise ValueError('Too many assists')
        if np.any(minutes[:,ix].sum(axis=1)>990):raise ValueError('Excess team minutes')
    return {'points':pts,'events':e,'start':start,'subcounts':subcounts,'goals':goals,'played':active|(e['yellow_cards']>0)|(red>0)}
