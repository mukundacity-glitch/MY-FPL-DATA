"""Pinned Day 3 analytical fixture replay. No full notebook cells execute."""
import ast
import json
import math
from hashlib import sha256
from pathlib import Path

import numpy as np
import pandas as pd

from .original_shared_return_replay import NOTEBOOK_SHA, GW15_HASHES, _kernel, load_gw15_roles

TEAM_SHA = {"team_projected_goals":"15ebe8eb33b530dab70a5030f78ce13ffeabbfd3c28e7d4696dd0aba4d79fa6e",
            "team_probabilities":"e4ffc30652f17261c191041f5847f0a7335ba89dc31ef9685c9baf64480803f9"}
FIELDS = ("appearance_points","expected_nonpenalty_goals","expected_penalty_goals","goal_points","expected_assists",
          "assist_points","clean_sheet_points","goals_conceded_deduction","save_points","penalty_save_points",
          "defcon_points","negative_event_deductions","bps_expected_score","bps_score_sd","bonus_points","fixture_expected_points")


def _dc(rate,position,pmf,probability_override=None):
    # Equivalent to Day 3 patched day3.live_evidence.dc_forecast: this is
    # not Day 1's DEFCON function. A non-playing player earns zero.
    if position=="GK" or all(m==0 for m,p in pmf if p>0):return 0.,0.
    if not math.isfinite(rate):return math.nan,math.nan
    lim={"DEF":10,"MID":12,"FWD":12}[position]
    ev=prob=app=0.
    for mins,p in pmf:
        mu=rate*mins/90;ev+=p*mu
        if mins>0:
            app+=p;term=math.exp(-mu);cdf=term
            for k in range(1,lim):term*=mu/k;cdf+=term
            prob+=p*max(0.,min(1.,1-cdf))
    return ev,min(app,probability_override if probability_override is not None else prob)


def _sources(notebook):
    raw=Path(notebook).read_bytes()
    if sha256(raw).hexdigest()!=NOTEBOOK_SHA: raise ValueError("unpinned source")
    lines="".join(json.loads(raw)["cells"][18]["source"]).splitlines(keepends=True)
    # Exact single fixture loop plus only numerical helpers, in the hashed notebook.
    nodes=ast.parse("".join(lines)).body
    names={"_vx_phase10_expected_floor_poisson","_vx_phase10_prob_ge_poisson","_vx_phase10_apply_fixture_minutes",
           "_vx_phase10_bonus_rank_simulation","_vx_phase10_competition_bonus_awards"}
    sel=[n for n in nodes if isinstance(n,ast.FunctionDef) and n.name in names]
    consts={"PHASE10_CLEAN_SHEET_MIN_MINUTES","PHASE10_BPS_RULES","PHASE10_BPS_SIGMA_FLOOR","PHASE10_BONUS_SEED",
            "PHASE10_BONUS_SIMULATIONS","PHASE10_ATTACK_ALLOCATION_MODEL","PHASE10_ASSIST_MODEL","PHASE10_CLEAN_SHEET_JOINT_MODEL",
            "PHASE10_DEFENSIVE_STATE_MODEL"}
    sel.extend(n for n in nodes if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in consts)
    if len(sel)!=len(names)+len(consts):raise ValueError("incomplete numeric helpers")
    loops=[n for n in nodes if isinstance(n,ast.For) and n.lineno==2077]
    if len(loops)!=1 or loops[0].end_lineno!=2413:raise ValueError('fixture loop no longer matches reviewed bounds')
    return (compile(ast.Module(sel,[]),'<approved-numerical-functions>','exec'),
            compile(ast.Module(loops,[]),'<approved-fixture-scoring>','exec'))


def audit(directory,*,notebook,core_root,observer=None):
    """Retrospective only. Fixture rest-days and team assistability are frozen
    inputs, not independently recreated from live feeds. No archived final
    point, goal/assist allocation, bonus, DEFCON, or BPS values feed scoring.
    """
    root=Path(directory)
    def read(n):
        b=(root/(n+'.json')).read_bytes()
        if sha256(b).hexdigest()!={**GW15_HASHES,**TEAM_SHA}[n]:raise ValueError(n+' digest mismatch')
        return json.loads(b)
    m,features,reference,teams,probs=map(read,("manifest","phase10_player_features","player_fixture_forecast","team_projected_goals","team_probabilities"))
    ref=pd.DataFrame(reference); fids=set(ref.fixture_id)
    rows=pd.DataFrame(features)
    if not rows.player_id.is_unique or ref.duplicated(['fixture_id','player_id']).any():raise ValueError('duplicate input')
    # The archive preserves ordering of player features, which affects seeded BPS ranks.
    ns=_kernel(notebook);defs,loop=_sources(notebook);exec(defs,ns)
    rest={(r['player_code'],r['team_id'],r['fixture_id']):r['fixture_rest_days'] for r in reference}
    if any(len(gr.team_assistability_rate.unique())!=1 or len(gr.team_assistability_reliability.unique())!=1 for _,gr in ref.groupby('team_id')):
        raise ValueError("team assist evidence is not stable")
    league=set(ref.fpl_assist_per_goal_rate)
    if len(league)!=1:raise ValueError("mixed league assistability")
    ns.update(_role=load_gw15_roles(core_root),_feature_by_team={tid:g.copy() for tid,g in rows.groupby('team_id',sort=False)},
              _current_team_code_by_id={k:k for k in set(ref.team_id)},
              _phase10_team_assist_profiles={int(t):{'assist_per_goal':g.iloc[0].team_assistability_rate,'reliability':g.iloc[0].team_assistability_reliability} for t,g in ref.groupby('team_id')},
              _phase10_projection_scope=pd.DataFrame([t for t in teams if t['fixture_id'] in fids]),
              _prob_idx=pd.DataFrame(probs).set_index('fixture_id'),_phase10_fixture_rows=[],
              _vx_phase10_fixture_rest_days=lambda code,tid,fid:rest[(code,tid,fid)] if rest[(code,tid,fid)] is not None else np.nan,
              _vx_phase10_defcon_forecast=_dc,PHASE10_FPL_ASSIST_PER_GOAL_RATE=league.pop(),
              PHASE10_VERSION=m['phase_versions']['phase10'],PHASE10_OUTPUT_MODE='RESEARCH_ONLY',
              PHASE10_TIMESTAMP=m['forecast_timestamp'])
    exec(loop,ns)
    df=pd.DataFrame(ns['_phase10_fixture_rows']);reference_by=ref.set_index(['fixture_id','player_id'])
    mismatch={};maximum={};count=0
    for fid,group in df.groupby('fixture_id',sort=False):
        bonuses=ns['_vx_phase10_bonus_rank_simulation'](group,fid).set_index('player_id')
        for _,r in group.iterrows():
            expected=reference_by.loc[(fid,r.player_id)]
            r.bonus_points=bonuses.loc[r.player_id,'bonus_points']
            r.fixture_expected_points+=r.bonus_points
            for k in FIELDS:
                e=abs(r[k]-expected[k]);maximum[k]=max(e,maximum.get(k,0))
                if not math.isfinite(e) or e>5e-9:mismatch[k]=mismatch.get(k,0)+1
            if observer:observer(int(fid),int(r.player_id),float(r.fixture_expected_points))
            count+=1
    if count!=len(reference):raise ValueError('fixture coverage mismatch')
    return dict(snapshot_id=m['snapshot_id'],fixtures=len(fids),fixture_player_rows=count,fields_per_row=len(FIELDS),
                mismatch_fields=mismatch,max_errors=maximum,bonus_draws=ns['PHASE10_BONUS_SIMULATIONS'],
                frozen_inputs=['player features','role history','team projections','fixture rest days','team/league assist calibration'],
                outcome='MISMATCH' if mismatch else 'MATCH')
