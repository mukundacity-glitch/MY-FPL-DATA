"""Rebuild GW15 from pre-deadline normalized observations, never from prior xPts."""
import gzip, json, subprocess, sys
from pathlib import Path
import pandas as pd

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'fpl_vortex_core/src')]
from shadow import metrics
from fpl_vortex_core.publishing.current_predictions import compute, team_observations, roster_context
from fpl_vortex_core.master import calculate_predictions

def read(rev,path):
    return json.loads(gzip.decompress(subprocess.check_output(['git','-C',str(ROOT),'show',rev+':'+path])))

def replay(provider, inputs_only=False):
    ref=read('99bbd5471c3224e43cb50a55d90f6d82e8aa65b6','exports/topic3_current/current-predictions.json.gz')
    pre=read('2cd6356eab317db1789fe11fa558192038b74f93','independent_data/archive/latest.json.gz')
    stamp=ref['metadata']['calculated_at']
    assert pre['through_gameweek']==14 and stamp<ref['metadata']['target_deadline']
    codes={t['id']:t['code'] for t in ref['teams']}
    roster=ref['roster']
    people={p['player_id']:p for p in roster}
    season='2026-27'
    weeks=list(range(1,15))
    settled=[dict(gameweek=f['event'],home_code=codes[f['team_h']],away_code=codes[f['team_a']],
                  kickoff_time=f['kickoff_time'],home_score=f['team_h_score'],away_score=f['team_a_score'],
                  fixture_id=f['id']) for f in pre['fixtures'] if f['event'] in weeks]
    _,obs=compute(provider,players=roster,fixtures=settled,season=season,cutoff=stamp,
                  settled_gameweeks=weeks,include_observations=True)
    matches,prior,previous,_=team_observations(provider,ref,obs['team_matches'],season)
    dc=[]
    for gw in weeks:
        for e in pre['live'][str(gw)]['elements']:
            pid=e['id']
            if pid not in people:
                continue
            s=e['stats']
            dc.append(dict(player_id=pid,player_code=people[pid]['player_code'],event=gw,
                defcon_minutes=s['minutes'],defcon_contributions=s['defensive_contribution'],
                defcon_appearances=int(s['minutes']>0),
                defcon_hits=sum(t['identifier']=='defensive_contribution' and t['points']>0
                    for line in e['explain'] for t in line['stats'])))
    def status(flag):
        return [dict(team_id=p['team_id'],player_id=p['player_id']) for p in roster if p['status']==flag]
    fixtures=[dict(f,started=False) for f in pre['fixtures'] if f['event']==15]
    assert all(f['kickoff_time']>stamp and not f['finished'] and f['team_h_score'] is None for f in fixtures)
    inputs=dict(team_match_rows=matches,team_context_rows=roster_context(ref['teams'],prior,stamp),
        player_rows=roster,role_rows=obs['role_rows'],player_match_rows=obs['player_match_rows_raw'],
        gameweek_rows=ref['player_history'],defcon_rows=dc,fixtures=fixtures,team_codes=codes,
        previous_season=previous,current_season=season,settled_gameweeks=weeks,target_gameweek=15,
        as_of=stamp,injuries=status('i'),suspensions=status('s'),include_return_distributions=False)
    if inputs_only:
        return inputs,pre,ref,prior
    new=metrics.calculate(**inputs)
    old=calculate_predictions(notebook=None,**inputs)
    for k in ('player_fixture','player_gameweek'):
        pd.testing.assert_frame_equal(new[k],old[k],check_exact=True)
    check=new['player_fixture'].set_index(['player_id','fixture_id']).sort_index()
    target=pd.DataFrame([p for p in ref['tables']['player_fixture'] if p['gameweek']==15]).set_index(['player_id','fixture_id']).sort_index()
    assert check.index.equals(target.index) and len(check)==679
    errors={k:float((check[k]-target[k]).abs().max()) for k in ['fixture_expected_points','expected_minutes','expected_assists','expected_goals','bonus_points','defcon_points']}
    return dict(provider=ref['metadata']['provider_commit'],origin=stamp,prior_fixtures=len(settled),
                players=len(check),identical_to_reference_code=True,archived_max_abs_delta=errors)

if __name__=='__main__':
    result=replay(Path(sys.argv[1]))
    print(result)
    Path(__file__).with_name('parity.json').write_text(json.dumps(result,indent=2)+'\n')
