"""Prospective, append-only fixture-points shadow receipts. No production path."""
from datetime import datetime,timezone,timedelta
from hashlib import sha256
from pathlib import Path
import argparse,gzip,json
import numpy as np
from elite_fixture_validation import build_minutes,result_metrics,distributions
from elite_fixture_sim import observations,rate_model,empirical_parameters,fixture_simulate
from elite_minutes_validation import score,errors
from elite_shadow import canonical,freeze,one_round,read_archive

def read_selected(path,archive,gw,now):
    raw=Path(path).read_bytes();obj=json.loads(gzip.decompress(raw));p=obj['payload']
    if sha256(canonical(p)).hexdigest()!=obj['sha256']:raise ValueError('Production archive checksum mismatch')
    meta=p['metadata'];deadline=datetime.fromisoformat(next(e for e in archive['bootstrap']['events'] if e['id']==gw)['deadline_time'])
    issued=datetime.fromisoformat(meta['calculated_at'])
    if meta['start_gameweek']!=gw or datetime.fromisoformat(meta['target_deadline'])!=deadline or not issued<=now<deadline or now-issued>timedelta(hours=8):
        raise ValueError('Stale or wrong predeadline selected edition')
    fs={f['fixture_id']:(f['home_team_id'],f['away_team_id']) for f in p['fixtures'] if f['gameweek']==gw}
    official={f['id']:(f['team_h'],f['team_a']) for f in archive['fixtures'] if f['event']==gw}
    if fs!=official:raise ValueError('Fixture mismatch')
    players=[r for r in p['players'] if r['gameweek']==gw and r['coverage']=='complete' and r['fixture_count']==1]
    if len({r['player_id'] for r in players})!=len(players):raise ValueError('Repeated selected player')
    return p,sha256(raw).hexdigest(),{r['player_id']:r for r in players}

def capture(archive_path,selected_path,commit,output_prefix,n):
    a,digest=read_archive(archive_path);now=datetime.now(timezone.utc);gw=a['next_gameweek'];ts=datetime.fromisoformat(a['source_snapshot_at'])
    deadline=datetime.fromisoformat(next(e for e in a['bootstrap']['events'] if e['id']==gw)['deadline_time'])
    if not ts<=now<deadline or now-ts>timedelta(hours=8) or a['through_gameweek']>=gw or not one_round(a,gw,False):
        raise ValueError('Source not a fresh predeadline complete single slate')
    if any(not one_round(a,w) for w in range(1,a['through_gameweek']+1)):raise ValueError('Historical blanks/doubles require attributed research extension')
    p,prod_digest,prod=read_selected(selected_path,a,gw,now)
    ids,roster,history,past,pmfs,adjusted=build_minutes(a,gw)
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
    code={name:sha256((Path(__file__).parent/name).read_bytes()).hexdigest() for name in ['elite_fixture_sim.py','elite_fixture_validation.py','elite_fixture_shadow.py','elite_minutes.py','elite_lineup.py']}
    payload={'scope':'prospective_research_only_no_activation','candidate':'joint_fixture_chance','origin_gameweek':gw,
             'captured_at':finish.isoformat(),'source_snapshot_at':a['source_snapshot_at'],'deadline':deadline.isoformat(),'source_git_commit':commit,'source_sha256':digest,'selected_production_sha256':prod_digest,
             'production_calculated_at':p['metadata']['calculated_at'],'provider_commit':a['source_commit'],
             'scenario_file':data.name,'scenario_sha256':sha256(data.read_bytes()).hexdigest(),'scenario_count':n,'prior_weeks':past,'code_sha256':code,
             'roster':actual_roster,'event_means':event_means,'fixture_identity':{str(f['fixture_id']):[f['home_team_id'],f['away_team_id']] for f in fs}}
    freeze(receipt,payload)
    print('Prospective capture',gw,len(ids),'players',n,'scenarios at',finish.isoformat())

def settle(receipt_path,scenario_path,archive_path,output):
    obj=json.loads(Path(receipt_path).read_text());p=obj['payload'];raw=Path(scenario_path).read_bytes()
    if sha256(canonical(p)).hexdigest()!=obj['sha256'] or sha256(raw).hexdigest()!=p['scenario_sha256']:raise ValueError('Changed forecast receipt')
    a,hash_=read_archive(archive_path);gw=p['origin_gameweek'];deadline=datetime.fromisoformat(p['deadline'])
    if datetime.fromisoformat(p['captured_at'])>=deadline or not one_round(a,gw) or a['through_gameweek']<gw:raise ValueError('Unsettled or invalid target')
    expected={str(f['id']):[f['team_h'],f['team_a']] for f in a['fixtures'] if f['event']==gw}
    if expected!=p['fixture_identity']:raise ValueError('Schedule changed')
    live={r['id']:r['stats'] for r in a['live'][str(gw)]['elements']};roster={r['id']:r for r in a['bootstrap']['elements']}
    sim=np.load(scenario_path);ids=sim['ids'].tolist()
    if ids!=[r['player_id'] for r in p['roster']]:raise ValueError('Scenario identity mismatch')
    matched=[i for i,r in enumerate(p['roster']) if ids[i] in live and ids[i] in roster and roster[ids[i]]['code']==r['player_code']]
    result={}
    for name,indices in [('all',matched),('warm',[i for i in matched if not p['roster'][i]['cold_no_prior_play']]),('cold',[i for i in matched if p['roster'][i]['cold_no_prior_play']])]:
        if not indices:continue
        pt=[live[ids[i]]['total_points'] for i in indices]
        y=np.array([[live[ids[i]]['minutes'],live[ids[i]]['starts'],int(live[ids[i]]['minutes']>0),int(live[ids[i]]['minutes']>=60)] for i in indices])
        m=sim['minutes'][:,indices];s=sim['starts'][:,indices]
        pred=np.column_stack((m.mean(axis=0),s.mean(axis=0),(m>0).mean(axis=0),(m>=60).mean(axis=0)))
        result[name]={'rows':len(indices),'candidate_points':result_metrics(distributions(sim['points'][:,indices]),pt),'candidate_minutes':score(pred,y),
                      'production_points':errors([p['roster'][i]['production_xpts'] for i in indices],pt),'production_minutes':errors([p['roster'][i]['production_xmins'] for i in indices],y[:,0]),
                      'coherence_violations':int(np.sum((pred[:,1]>pred[:,2]+1e-9)|(pred[:,3]>pred[:,2]+1e-9)|(pred[:,0]<pred[:,2]+59*pred[:,3]-1e-7)|(pred[:,0]>59*pred[:,2]+31*pred[:,3]+1e-7)))}
    freeze(output,{'scope':'prospective_fixture_research_settlement','gameweek':gw,'receipt_sha256':obj['sha256'],'actual_archive_sha256':hash_,'matched':len(matched),'forecast_rows':len(ids),'metrics':result})
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='command',required=True)
    c=sub.add_parser('capture');c.add_argument('archive');c.add_argument('selected');c.add_argument('commit');c.add_argument('prefix');c.add_argument('--n',type=int,default=2048)
    s=sub.add_parser('settle');s.add_argument('receipt');s.add_argument('scenarios');s.add_argument('archive');s.add_argument('output')
    x=parser.parse_args()
    if x.command=='capture':capture(x.archive,x.selected,x.commit,x.prefix,x.n)
    else:settle(x.receipt,x.scenarios,x.archive,x.output)
