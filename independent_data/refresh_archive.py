"""Independent ingestion job; consumers use only the verified stored archive."""
import csv,gzip,hashlib,io,json,os,shutil,tempfile
from pathlib import Path
from datetime import datetime,timezone
from concurrent.futures import ThreadPoolExecutor
import requests
import accuracy_core as core
from refresh_data import refresh as official_refresh
from player_data import FIELDS,sample_eo
from vortex_forecast import fetch_model
from archive_reader import review_period
from edition_pair import provider_ref
ROOT=Path(__file__).resolve().parent
UPSTREAM='olbauday/FPL-Core-Insights'

def fetch(url):
    response=requests.get(url,timeout=(10,50));response.raise_for_status();return response

def clock(row):
    minute=float(row['minute']);added=row.get('added_time')
    if not minute.is_integer() or not 0<=minute<=120:raise ValueError('Invalid goal minute')
    if added and (minute not in (45,90) or float(added)<0):raise ValueError('Ambiguous stoppage time')
    return min(90,int(minute))

def main(out=None):
    out=Path(out or ROOT/'archive');out.parent.mkdir(parents=True,exist_ok=True)
    snapshot=official_refresh(ROOT/'cache/official.json');boot=snapshot['bootstrap'];fixtures=snapshot['fixtures'];period=core.reporting_period(boot,fixtures)
    now=datetime.now(timezone.utc);future=[e for e in boot['events'] if datetime.fromisoformat(e['deadline_time'].replace('Z','+00:00'))>now];nxt=min(future,key=lambda e:e['deadline_time'])
    period=review_period(period,fixtures,nxt['id']-1,snapshot['retrieved_at'])
    current=period['gameweek'];teams={t['id']:t for t in boot['teams']};bycode={t['code']:t for t in boot['teams']}
    # Select the exact verified forecast before loading provider history. A moving
    # upstream head can advance independently and must never be mixed into this edition.
    model,model_receipt=fetch_model(nxt['id'],now,deadline=nxt['deadline_time'])
    commit=provider_ref(model_receipt)
    # Repository uses YYYY-YYYY rather than the display-season YY suffix.
    year=core.season_start_year(boot);base=f'https://raw.githubusercontent.com/{UPSTREAM}/{commit}/data/{year}-{year+1}'
    def read(gw):
        prefix=f'{base}/By%20Gameweek/GW{gw}';result={}
        for filename in ('fixtures.csv','shots.csv','playerstats.csv'):
            response=fetch(prefix+'/'+filename);result[filename]={'rows':list(csv.DictReader(io.StringIO(response.text))),'url':response.url,'sha256':hashlib.sha256(response.content).hexdigest()}
        return gw,result
    with ThreadPoolExecutor(max_workers=6) as pool:source=dict(pool.map(read,range(1,current+1)))
    archives=[];fallback_cache={};provider_cache=ROOT/'cache/providers';provider_cache.mkdir(parents=True,exist_ok=True);fotmob_denied=False
    for fixture in period['fixtures']:
        gw=fixture['event'];home,away=teams[fixture['team_h']],teams[fixture['team_a']];expected=(fixture['team_h_score'],fixture['team_a_score']);matches=[];goals=[];reason=None
        try:
            for m in source[gw]['fixtures.csv']['rows']:
                if m.get('tournament')!='prem':continue
                if int(float(m['home_team']))==home['code'] and int(float(m['away_team']))==away['code'] and m['kickoff_time'][:10]==fixture['kickoff_time'][:10]:matches.append(m)
            if len(matches)!=1:raise ValueError('Source league fixture missing/ambiguous')
            m=matches[0]
            if (int(float(m['home_score'])),int(float(m['away_score'])))!=expected or m['finished'].lower()!='true':raise ValueError('Source score/status mismatch')
            for s in source[gw]['shots.csv']['rows']:
                if s['match_id']!=m['match_id'] or s['outcome'].lower()!='goal':continue
                if s['is_home'] not in ('True','False'):raise ValueError('Unknown scoring side')
                goals.append({'minute':clock(s),'side':'h' if s['is_home']=='True' else 'a','source_index':s['shot_index']})
            goals.sort(key=lambda g:(g['minute'],int(g['source_index'])))
            core._timeline_from_verified_goals(goals,expected)
            provenance={'provider':'FPL-Core-Insights','repository':UPSTREAM,'commit':commit,'match_id':m['match_id'],'url':source[gw]['shots.csv']['url'],'sha256':source[gw]['shots.csv']['sha256']}
        except (KeyError,ValueError,TypeError) as error:
            reason=str(error);provider=None
            if not fotmob_denied:
                try:
                    core._verified_fotmob_fixture(fixture,home['name'],away['name'],expected,core._fotmob_name_map(boot),{},provider_cache)
                    stored=json.loads((provider_cache/f'fpl_{fixture["id"]}.json').read_text());goals=stored['goals'];provider='FotMob';provenance=stored
                except (ValueError,KeyError,TypeError,OSError,requests.RequestException) as error:
                    response=getattr(error,'response',None)
                    if response is not None and response.status_code in (401,403):fotmob_denied=True
            if provider is None:
                core._verified_espn_fixture(fixture,home['name'],away['name'],expected,fallback_cache,provider_cache)
                stored=json.loads((provider_cache/f'fpl_{fixture["id"]}_espn.json').read_text());goals=stored['goals'];provenance=stored
        minutes=core._timeline_from_verified_goals(goals,expected)
        archives.append({'fixture_id':fixture['id'],'gameweek':gw,'home':home['id'],'away':away['id'],'score':list(expected),'kickoff':fixture['kickoff_time'],'goals':goals,'home_minutes':minutes,'provenance':provenance,'supplement_reason':reason})
    fields=tuple(dict.fromkeys(FIELDS+('own_goals',)))
    limited=core.cumulative_player_bootstrap(boot,period,('minutes','expected_goals','goals_scored','defensive_contribution'),ROOT/'cache/events')
    # FPL cumulative bootstrap and independently fetched event/live histories must agree.
    original={p['id']:p for p in boot['elements']}
    for p in limited['elements']:
        for field in ('minutes','expected_goals','goals_scored','defensive_contribution'):
            if abs(float(original[p['id']].get(field,0))-float(p[field]))>.021:raise ValueError(f'Cumulative FPL mismatch {p["id"]} {field}')
    live={gw:json.loads((ROOT/f'cache/events/{year}_GW{gw}.json').read_text()) for gw in range(1,current+1)}
    eo=sample_eo(current)
    expected_identity={p['id']:(p['code'],p['team']) for p in boot['elements']}
    model_identity={p['id']:(p['code'],p['teamId']) for p in model['snapshot']['players']}
    if model_identity!=expected_identity:raise ValueError('Canonical forecast roster differs from current official archive roster')
    model['predictions']=[{**r,'gameweeks':[v for v in r['gameweeks'] if v['gw']==nxt['id']]} for r in model['predictions']]
    model={k:model[k] for k in ('targetGw','deadlineAt','computedAt','retrievedAt','season','snapshot','predictions','calibration','modelVersion')}
    totals={t['id']:{'winning':0.,'drawing':0.,'losing':0.,'matches':0} for t in boot['teams']}
    for a in archives:
        for state,value in a['home_minutes'].items():totals[a['home']][state]+=value
        for state in ('winning','drawing','losing'):totals[a['away']][state]+=a['home_minutes'][{'winning':'losing','losing':'winning','drawing':'drawing'}[state]]
        totals[a['home']]['matches']+=1;totals[a['away']]['matches']+=1
    state_rows=[]
    for tid,v in totals.items():
        minutes=v['matches']*90
        if minutes<=0 or abs(sum(v[s] for s in ('winning','drawing','losing'))-minutes)>1e-7:raise ValueError('Incomplete team minutes')
        state_rows.append({'team_id':tid,'team':teams[tid]['name'],'matches':v['matches'],'minutes':minutes,**{s:100*v[s]/minutes for s in ('winning','drawing','losing')}})
    # Compact official data, retaining all fields consumed by the existing notebook/cards.
    bkeys=('id','code','team','element_type','web_name','first_name','second_name','now_cost','selected_by_percent','status','chance_of_playing_next_round')+fields
    slimboot={'elements':[{k:p.get(k) for k in bkeys} for p in boot['elements']],'teams':boot['teams'],'events':boot['events'],'element_types':boot['element_types']}
    slimlive={str(gw):{'elements':[{'id':r['id'],'stats':{k:r['stats'].get(k,0) for k in fields},'explain':r.get('explain',[])} for r in payload['elements']]} for gw,payload in live.items()}
    slimfixtures=[{k:f.get(k) for k in ('id','event','team_h','team_a','team_h_score','team_a_score','kickoff_time','finished','finished_provisional','started','team_h_difficulty','team_a_difficulty','stats')} for f in fixtures]
    archive={'schema_version':1,'generated_at':datetime.now(timezone.utc).isoformat(),'source_snapshot_at':snapshot['retrieved_at'],'through_gameweek':current,'next_gameweek':nxt['id'],'review_confirmed':not period['provisional'] and not period['pending_fixture_ids'],'period':core.period_metadata(period),'bootstrap':slimboot,'fixtures':slimfixtures,'live':slimlive,'timelines':archives,'game_state':state_rows,'eo':eo,'model':model,'model_receipt':model_receipt,'source_repository':UPSTREAM,'source_commit':commit,'runtime_provider_calls_required':False,'source_notes':'FPL-Core-Insights data credited to its maintainers. FPL authoritative for official statistics. FotMob/ESPN used only by ingestion to verify gaps; original provider provenance retained.'}
    from archive_reader import validate
    validate(archive)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        temp=Path(tmp);payload=gzip.compress(json.dumps(archive,ensure_ascii=False,separators=(',',':')).encode(),mtime=0);(temp/'latest.json.gz').write_bytes(payload)
        status={'schema_version':1,'generated_at':archive['generated_at'],'through_gameweek':current,'next_gameweek':nxt['id'],'verified_fixtures':len(archives),'expected_fixtures':len(period['fixtures']),'source_commit':commit,'sha256':hashlib.sha256(payload).hexdigest(),'provider_counts':dict(__import__('collections').Counter(a['provenance']['provider'] for a in archives)),'model_computed_at':model['computedAt'],'complete':True,'review_complete':not period['pending_fixture_ids'],'pending_fixture_ids':period['pending_fixture_ids']}
        if status['verified_fixtures']!=status['expected_fixtures']:raise ValueError('Incomplete coverage')
        (temp/'status.json').write_text(json.dumps(status,indent=2));
        with (temp/'game_state.csv').open('w') as f:
            writer=csv.DictWriter(f,fieldnames=list(state_rows[0]));writer.writeheader();writer.writerows(state_rows)
        # Preserve previous versions, and install only a complete verified set.
        out.mkdir(parents=True,exist_ok=True)
        for p in temp.iterdir():os.replace(p,out/p.name)
    print(json.dumps(status),flush=True)
if __name__=='__main__':main()
