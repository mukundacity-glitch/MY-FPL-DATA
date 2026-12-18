"""Offline experiments. Supply private notebook and a pinned fpl-site Git clone."""
from __future__ import annotations
import ast, gzip, json, math, statistics, subprocess, sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, UTC
from hashlib import sha256
from pathlib import Path
from statistics import mean
from typing import Any
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'consumer'),str(ROOT/'fpl_vortex_core/src')]
from phase4_benchmark import historical, portable_v5

def get(repo, ref, path):
    return subprocess.check_output(['git','-C',str(repo),'show',ref+':'+path])

def recover(path):
    raw = Path(path).read_bytes()
    if sha256(raw).hexdigest() != 'c209a76c86254c176f8bcbae1bce78c15fcc239adbbfd258ccc705771371505f':
        raise ValueError('Wrong private research input')
    cells = [ast.parse(''.join(c['source'])) for c in json.loads(raw)['cells'] if c['cell_type']=='code']
    nodes = []
    for cell in cells:
        for n in cell.body:
            if isinstance(n,ast.FunctionDef) and n.name in ('num','integer','clamp','iso_time'):
                nodes.append(n)
            if isinstance(n,ast.ClassDef) and n.name=='Forecast':
                nodes.append(n)
            if isinstance(n,ast.ClassDef) and n.name=='DecisionEngine':
                n.body = [m for m in n.body if isinstance(m,ast.FunctionDef) and m.name in
                          ('rate_teams','fixture_rates','create_player_stats','player_for_gw')]
                nodes.append(n)
    ns = globals().copy()
    exec(compile(ast.Module(nodes,[]),'v4_math_only','exec'),ns)
    return ns['DecisionEngine'],len(cells)

def index(rows):
    return {p['id']:p for p in rows}

def run(private, site):
    Engine,n = recover(private)
    ev = dict(v46_cells_parsed=n, historical=historical(ROOT))
    arc=json.loads(gzip.decompress(get(ROOT,'1f1b4d1d93526e71b0f4cff01a5e242b2757afc5','independent_data/archive/latest.json.gz')))
    assert arc['through_gameweek']==15
    live = {w:{p['id']:p['stats'] for p in arc['live'][str(w)]['elements']} for w in range(1,16)}
    ref=json.loads(gzip.decompress(get(ROOT,'99bbd5471c3224e43cb50a55d90f6d82e8aa65b6','exports/topic3_current/current-predictions.json.gz')))
    v3={p['player_id']:(p['analytical_xpts'],p['expected_minutes']) for p in ref['tables']['player_gameweek'] if p['gameweek']==15}
    ev['v3_origin']=ref['metadata']['calculated_at']
    pre=json.loads(gzip.decompress(get(ROOT,'2cd6356eab317db1789fe11fa558192038b74f93','independent_data/archive/latest.json.gz')))
    assert pre['through_gameweek']==14
    prior=[index(pre['live'][str(w)]['elements']) for w in range(1,15)]
    for rev,cut in [('974770019b49d8b081a3b510eb5463b7899cb626','2026-12-11T07:12:56Z'),
                    ('df1f67fc15aaf1fa4a06ca0a4861cbfc6c50775c','2026-12-12T01:38:20Z')]:
        boot,fx,fdr=[json.loads(get(site,rev,f)) for f in ('data/fpl_api/bootstrap.json','data/fpl_api/fixtures.json','data/fdr/forecasts.json')]
        snap=dict(bootstrap=boot,fixtures=fx,fdr=fdr,official_observed_at=cut,as_of=cut)
        pred=portable_v5.run_snapshot(snap,model_id=portable_v5.MODEL_ID,horizon=1)
        assert pred['metadata']['start_gameweek']==15
        assert datetime.fromisoformat(ev['v3_origin'])<datetime.fromisoformat(pred['metadata']['target_deadline'])
        v5={p['player_id']:(p['xpts'],p['expected_minutes']) for p in pred['player_gameweek']}
        e=Engine()
        e.teams=index(boot['teams'])
        e.players=index(boot['elements'])
        e.completed=[f for f in fx if f['finished'] and 1<=f['event']<15]
        e.events=[15]
        e.fixtures=defaultdict(list)
        for f in fx:
            if f['event']==15:
                for side in ('team_h','team_a'):
                    e.fixtures[15,f[side]].append((f,side=='team_h'))
        e.team_rates=e.rate_teams()
        e.news,e.odds,e.stats,e.snapshot={},{},{},{'summaries':{}}
        e.create_player_stats()
        ids=sorted(v3.keys() & v5.keys() & live[15].keys() & e.players.keys())
        v4={pid:(p.xp,p.minutes) for pid in ids for p in [e.player_for_gw(pid,15)]}
        diffs={k:sum(p[k]!=e.players[p['player_id']][k] for p in ref['roster'])
               for k in ('starts','minutes','chance_of_playing_next_round','status')}
        contexts=portable_v5.fdr.validated_rows(fdr,fx,e.teams,now=datetime.fromisoformat(cut))
        v5_recent={}
        for pid in ids:
            player=e.players[pid]
            tid=player['team']
            history=[week[pid]['stats'] for week in prior if pid in week and week[pid]['explain']]
            mins=portable_v5.model.xmins_estimate(player,{'history':history})[0]
            [(fixture,home)]=e.fixtures[15,tid]
            opp=fixture['team_a' if home else 'team_h']
            ctx=contexts[fixture['id'],tid]
            x=portable_v5.model.fixture_projection(player,e.teams[tid],e.teams[opp],ctx['fdr'],mins,home,is_next=True,fixture_context=ctx)
            v5_recent[pid]=(round(x['xpts'],2),mins)
        ev[rev]=dict(roster_differences=diffs,origin_proxy=cut,n=len(ids),snapshot=pred['metadata'],mae={
            name:{k:mean(abs(rows[pid][i]-live[15][pid][k]) for pid in ids)
                  for i,k in enumerate(['total_points','minutes'])}
            for name,rows in [('v3',v3),('v46_base',v4),('v5',v5),('v5_recent_sensitivity',v5_recent)]})
    e.teams={i:{} for i in range(1,21)}
    e.completed=[]
    ev['folds']=[]
    for w in range(1,16):
        e.team_rates=e.rate_teams()
        teams=[]
        matches=[f for f in arc['fixtures'] if f['event']==w and f['finished']]
        for f in matches:
            for rate,k in zip(e.fixture_rates(f),('team_h_score','team_a_score')):
                goals=f[k]
                teams.append([abs(rate-goals),abs(1.42-goals),(math.exp(-rate)-(goals==0))**2])
        e.completed.extend(matches)
        errs=[]
        for pid,s in live[w].items():
            hist=[live[t][pid] for t in range(1,w) if pid in live[t]]
            if not sum(p['starts'] for p in hist):
                continue
            mins=portable_v5.model.xmins_estimate({}, {'history':hist})[0]
            simple=portable_v5.model.xmins_estimate({k:sum(r[k] for r in hist) for k in ('minutes','starts')})[0]
            errs.append([abs(simple-s['minutes']),abs(mins-s['minutes']),abs(mean(p['minutes'] for p in hist[-6:])-s['minutes']),
                         abs(mean(p['total_points'] for p in hist[-6:])-s['total_points'])])
        ev['folds'].append(dict(gw=w,sides=len(teams),prior_starters=len(errs),
            **dict(zip(['v46_goal_mae','constant_goal_mae','v46_cs_brier'],map(mean,zip(*teams)))),
            **dict(zip(['v5_no_summary_minutes_mae','v5_minutes_mae','rolling_minutes_mae','rolling_points_mae'],map(mean,zip(*errs))))))
    ev['weighted']={k:sum(f.get(k,0)*f[count] for f in ev['folds'])/sum(f[count] for f in ev['folds'])
                    for k in ev['folds'][-1] if k.endswith(('mae','brier'))
                    for count in ['prior_starters' if 'minutes' in k or 'points' in k else 'sides']}
    return ev

if __name__=='__main__':
    Path(__file__).with_name('evidence.json').write_text(json.dumps(run(*sys.argv[1:]),indent=2,allow_nan=False)+'\n')
