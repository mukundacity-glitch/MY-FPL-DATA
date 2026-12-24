"""Separate prospective cold-participation challenger; preserves prior frozen code.
Train only on the two authenticated GW15–16 roster cohorts and fix the
posterior for prospective comparison. No production path or old receipt edits.
"""
from datetime import datetime,timezone,timedelta
from hashlib import sha256
from pathlib import Path
import argparse
import numpy as np
from elite_fixture_validation import build_minutes,PRE,ACTUAL,read
from elite_fixture_sim import observations,rate_model,empirical_parameters,fixture_simulate
from elite_minutes import MINUTES,summarize
from elite_shadow import freeze,one_round,read_archive
from elite_fixture_shadow import read_selected,settle
from elite_cold_start import cohort

def capture_cold(archive_path,selected_path,commit,output_prefix,n,pre15_path,pre16_path,settled16_path):
    a,digest=read_archive(archive_path);now=datetime.now(timezone.utc);gw=a['next_gameweek'];ts=datetime.fromisoformat(a['source_snapshot_at'])
    deadline=datetime.fromisoformat(next(e for e in a['bootstrap']['events'] if e['id']==gw)['deadline_time'])
    if not ts<=now<deadline or now-ts>timedelta(hours=8) or a['through_gameweek']>=gw or not one_round(a,gw,False):
        raise ValueError('Source not a fresh predeadline complete single slate')
    if any(not one_round(a,w) for w in range(1,a['through_gameweek']+1)):raise ValueError('Historical blanks/doubles require attributed research extension')
    p,prod_digest,prod=read_selected(selected_path,a,gw,now)
    ids,roster,history,past,pmfs,adjusted=build_minutes(a,gw)
    # Training cohorts are earlier, immutable predeadline roster snapshots.
    if gw<=16:raise ValueError('Cold prospective candidate must follow training cohorts')
    settled=read(settled16_path,ACTUAL)
    train15=cohort(read(pre15_path,PRE[15]),settled,15);train16=cohort(read(pre16_path,PRE[16]),settled,16)
    train=[*train15.values(),*train16.values()]
    cold_p=(sum(r['minutes']>0 for r in train)+.5)/(len(train)+1)
    for j,h in enumerate(history):
        if any(r['minutes']>0 for _,r in h):continue
        old=adjusted[j,MINUTES>0].sum()
        if old<=0:continue
        adjusted[j,MINUTES>0]*=cold_p/old;adjusted[j,0]=1-cold_p
        summarize(adjusted[j])
    if set(ids)!=set(prod) or any(prod[i]['team_id']!=roster[i]['team'] for i in ids):raise ValueError('Full roster identity mismatch; withhold forecast')
    rows,_=observations(a,past,roster);par=empirical_parameters(rows);rates=rate_model(rows,ids,[roster[p]['element_type'] for p in ids])
    actual_roster=[{'player_id':i,'player_code':roster[i]['code'],'team_id':roster[i]['team'],'position':roster[i]['element_type'],'cold_no_prior_play':not any(r['minutes']>0 for _,r in h),
                    'production_xpts':prod[i]['analytical_xpts'],'production_xmins':prod[i]['expected_minutes']} for i,h in zip(ids,history)]
    points=np.zeros((n,len(ids)),np.int16);played=np.zeros_like(points,bool);mins=np.zeros_like(points,np.int8);starts=np.zeros_like(points,bool)
    event_means={};goals_by={};idx_map={i:j for j,i in enumerate(ids)}
    fs=[f for f in p['fixtures'] if f['gameweek']==gw]
    for f in fs:
        sides=[f['home_team_id'],f['away_team_id']];players=[i for i in ids if roster[i]['team'] in sides];idx=[idx_map[i] for i in players]
        pos=[roster[i]['element_type'] for i in players];team=[np.array([j for j,i in enumerate(players) if roster[i]['team']==s]) for s in sides]
        sim=fixture_simulate(players,pos,team,adjusted[idx],[f['model_lambda_home'],f['model_lambda_away']],rates,par,n,20261224+gw*1000+f['fixture_id'])
        points[:,idx]=sim['points'];played[:,idx]=sim['played'];mins[:,idx]=sim['events']['minutes'];starts[:,idx]=sim['start']
        event_means.update({str(i):{k:float(v[:,j].mean()) for k,v in sim['events'].items()} for j,i in enumerate(players)})
        goals_by[str(f['fixture_id'])]=sim['goals']
    finish=datetime.now(timezone.utc)
    if finish>=deadline:raise ValueError('Capture finished after deadline')
    prefix=Path(output_prefix);prefix.parent.mkdir(parents=True,exist_ok=True)
    data=Path(str(prefix)+'.npz');receipt=Path(str(prefix)+'.json')
    if data.exists() or receipt.exists():raise FileExistsError('Records are append-only')
    with data.open('xb') as fh:np.savez_compressed(fh,ids=np.array(ids),points=points,played=played,minutes=mins,starts=starts,**{'goals_'+k:v for k,v in goals_by.items()})
    code={name:sha256((Path(__file__).parent/name).read_bytes()).hexdigest() for name in ['elite_fixture_sim.py','elite_fixture_validation.py','elite_fixture_shadow.py','elite_cold_fixture_shadow.py','elite_cold_start.py','elite_minutes.py','elite_lineup.py']}
    payload={'scope':'prospective_research_only_no_activation','candidate':'joint_fixture_cold_posterior','cold_posterior':cold_p,'cold_training':{'gws':[15,16],'cold_rows':len(train),'appearances':sum(r['minutes']>0 for r in train),'pre15_sha256':PRE[15],'pre16_sha256':PRE[16],'outcomes_sha256':ACTUAL},'origin_gameweek':gw,
             'captured_at':finish.isoformat(),'source_snapshot_at':a['source_snapshot_at'],'deadline':deadline.isoformat(),'source_git_commit':commit,'source_sha256':digest,'selected_production_sha256':prod_digest,
             'production_calculated_at':p['metadata']['calculated_at'],'provider_commit':a['source_commit'],
             'scenario_file':data.name,'scenario_sha256':sha256(data.read_bytes()).hexdigest(),'scenario_count':n,'prior_weeks':past,'code_sha256':code,
             'roster':actual_roster,'event_means':event_means,'fixture_identity':{str(f['fixture_id']):[f['home_team_id'],f['away_team_id']] for f in fs}}
    freeze(receipt,payload)
    print('Prospective capture',gw,len(ids),'players',n,'scenarios at',finish.isoformat())


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('archive');parser.add_argument('selected');parser.add_argument('commit');parser.add_argument('prefix');parser.add_argument('pre15');parser.add_argument('pre16');parser.add_argument('settled16');parser.add_argument('--n',type=int,default=2048)
    a=parser.parse_args();capture_cold(a.archive,a.selected,a.commit,a.prefix,a.n,a.pre15,a.pre16,a.settled16)
