"""Fixed-parameter coherent-minute candidate validation, research-only.
GW10–15 retrospective review (earlier official observations, neutral historical injury flags),
plus a separate replay of canonical GW16 xMins issued before its deadline against settled results.
No GW16 results tune the parameters. Candidate code was created after settlement; not a prospective prediction.
"""
from collections import defaultdict
from datetime import datetime
import gzip, hashlib, json, sys
from pathlib import Path
from math import fsum
from statistics import mean
from vortex_math import metrics
from vortex_math._core.player import xmins_estimate, _appearance_components
from rolling_probability_baseline import load_rounds, score_binary
from start_probability_validation import prior_rounds_at_origin, calibration

PRIOR='7d3a8082a5c36184d95fef8acd18a7da857ffd0e819565fa1fd615408f34a129'
BEFORE='dcab3ad64361f2c07b217ad6dd687bf5d0b1086f68efd30390eef5d644999e80'
ACTUAL='174ba6017de5b4ced9302c0cbc97baaf8b9538d7199bd2767ef3ee33a971c2bc'
ORIGIN='2026-12-18T20:55:48Z'


def read(path, digest):
    raw=Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError('Wrong source hash')
    return raw,json.loads(gzip.decompress(raw))


def evaluate_origin(history, target, xmins, actual, reference):
    joint=metrics.candidate_joint_minutes_distributions(history,xmins,target,single_fixture_round=True)
    pool=[s for rows in history.values() for _,s in rows];prior=mean(s['starts'] for s in pool)
    paired=defaultdict(list);coherence=defaultdict(int)
    for pid,v in joint.items():
        if pid not in actual:continue
        expected=xmins[pid];star=metrics.candidate_start_probability([(w,bool(s['starts'])) for w,s in history[pid]],target_gameweek=target,prior_probability=prior)
        app,sixty=reference[pid];s=actual[pid];a=int(s['minutes']>0);x=int(s['minutes']>=60);b=int(s['starts']>=1)
        for name,p,t in [('start_candidate',star,b),('start_joint',v['starting_probability'],b),('appearance_incumbent',app,a),('appearance_joint',v['appearance_probability'],a),('sixty_incumbent',sixty,x),('sixty_joint',v['sixty_probability'],x)]:paired[name].append((min(1,max(0,p)),t))
        coherence['rows']+=1
        if star>app+1e-8:coherence['independent_start_gt_appearance']+=1
        if expected<app+59*sixty-1e-8 or expected>59*app+31*sixty+1e-8:coherence['incumbent_minute_event_infeasible']+=1
        if v['starting_probability']>v['appearance_probability']+1e-8 or v['sixty_probability']>v['appearance_probability']+1e-8:coherence['joint_event_violation']+=1
        if abs(v['xmins']-expected)>1e-8:coherence['joint_mean_mismatch']+=1
    return paired,dict(coherence)


def summarize(paired):return {key:{**score_binary(rows),**calibration(rows)} for key,rows in paired.items()}


def validate(prior_path,before_path,actual_path):
    raw,pre=read(prior_path,PRIOR);_,forecast=read(before_path,BEFORE);_,settled=read(actual_path,ACTUAL);rounds=load_rounds(raw,PRIOR)
    folds=[];agg=defaultdict(list)
    def histories(weeks):
        h=defaultdict(list)
        for gw in weeks:
            for pid,s in rounds[gw].items():h[pid].append((gw,s))
        return {pid:rows for pid,rows in h.items() if any(s['minutes']>0 for _,s in rows)}
    for target in range(10,16):
        past=prior_rounds_at_origin(pre,target);h=histories(past)
        xmins={pid:xmins_estimate({'status':'a','chance_of_playing_next_round':None},{'history':[s for _,s in rows]})[0] for pid,rows in h.items()}
        ref={pid:_appearance_components(x)[1:] for pid,x in xmins.items()};scores,coherence=evaluate_origin(h,target,xmins,rounds[target],ref)
        for k,v in scores.items():agg[k].extend(v)
        folds.append(dict(gw=target,prior_weeks=past,coherence=coherence,scores=summarize(scores)))
    ev=next(e for e in settled['bootstrap']['events'] if e['id']==16);assert ev['data_checked'] and ev['finished'] and datetime.fromisoformat(pre['source_snapshot_at'])<=datetime.fromisoformat(ORIGIN)<datetime.fromisoformat(ev['deadline_time'])
    assert forecast['metadata']['archive_sha256']==PRIOR and forecast['metadata']['gameweek']==16 and settled['through_gameweek']>=16 and '16' not in pre['live']
    past=prior_rounds_at_origin(pre,16);h=histories(past);p={r['player_id']:r for r in forecast['players']};h={pid:rows for pid,rows in h.items() if pid in p};actual={r['id']:r['stats'] for r in settled['live']['16']['elements']};pre_roster={r['id']:r['code'] for r in pre['bootstrap']['elements']};actual_roster={r['id']:r['code'] for r in settled['bootstrap']['elements']}
    pre_fixtures={f['id']:f for f in pre['fixtures'] if f['event']==16};actual_fixtures={f['id']:f for f in settled['fixtures'] if f['event']==16};assert len(pre_fixtures)==10 and pre_fixtures.keys()==actual_fixtures.keys()
    for fid,f in actual_fixtures.items():assert f['finished'] and not pre_fixtures[fid]['finished'] and all(f[k]==pre_fixtures[fid][k] for k in ['team_h','team_a','kickoff_time','event'])
    for pid in h:assert p[pid]['coverage']=='complete' and len(p[pid]['fixtures'])==1 and pre_roster[pid]==actual_roster[pid] and p[pid]['fixtures'][0]['fixture_id'] in actual_fixtures
    xmins={pid:p[pid]['xmins'] for pid in h};ref={pid:(p[pid]['fixtures'][0]['appearance_probability'],p[pid]['fixtures'][0]['sixty_probability']) for pid in h}
    scores,coherence=evaluate_origin(h,16,xmins,actual,ref)
    return dict(scope='research_only_no_activation',parameters={'prior_weight':.5,'half_life':1.5,'canonical_xmins_conditioning':True},archive_sha256=PRIOR,original_forecast_sha256=BEFORE,settled_sha256=ACTUAL,review={'folds':folds,'aggregate':summarize(agg)},holdout={'gameweek':16,'prior_weeks':past,'forecast_rows':len(p),'eligible_prior_appeared':len(h),'cold_start_or_missing':len(p)-len(h),'coherence':coherence,'scores':summarize(scores),'scope':'retrospective replay using original pre-deadline xMins, not prospective probability issuance'},release_status='candidate_not_production')

if __name__=='__main__':
    print(json.dumps(validate(*sys.argv[1:]),indent=2,allow_nan=False))
