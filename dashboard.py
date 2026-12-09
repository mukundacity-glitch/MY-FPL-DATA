"""Independent FPL Vortex analytics: official API plus optional verified model snapshot.
No references to a third-party spreadsheet or Google Drive in the data path.
"""
from __future__ import annotations
import argparse, collections, io, json, math, os, re, tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import requests
from PIL import Image, ImageDraw, ImageFont
from day3_fixture import fixture_check, render_publishable
from price_watch import price_rows, rate_state, render as render_price_watch, HEADERS as PRICE_HEADERS, missing_media as missing_price_media

ROOT = Path(__file__).resolve().parent
API = 'https://fantasy.premierleague.com/api/'
ET = ZoneInfo('America/New_York')
POSITIONS = {1:'GK', 2:'DEF', 3:'MID', 4:'FWD'}
TOP = 12
from captions import write_caption
SHEETS = ['Start Here','Player Data','Insights','Transfer Picks','Top 100 Template','Top 100 Transfers','Team Form - Last 5','Fixture Difficulty','Price Watch','Player xPts','Expected Minutes','Haul Potential','xPts Value']
WORKBOOK_SHEETS = SHEETS + ['Model Confidence']
SHORT = {'Arsenal':'ARS','Aston Villa':'AVL','Bournemouth':'BOU','Brentford':'BRE','Brighton':'BHA','Chelsea':'CHE','Coventry City':'COV','Crystal Palace':'CRY','Everton':'EVE','Fulham':'FUL','Hull City':'HUL','Ipswich Town':'IPS','Leeds':'LEE','Liverpool':'LIV','Man City':'MCI','Man Utd':'MUN','Newcastle':'NEW',"Nott'm Forest":'NFO','Spurs':'TOT','Sunderland':'SUN'}

def num(v):
    try:
        n=float(v); return n if math.isfinite(n) else None
    except (TypeError,ValueError): return None

def rnd(v,n=2): return round(v,n) if v is not None else None

def pct(v): return rnd(v*100,1) if v is not None else None

def dt(v): return datetime.fromisoformat(v.replace('Z','+00:00'))

def load(p): return json.loads(Path(p).read_text(encoding='utf-8'))

def get(path, params=None):
    r=requests.get(API+path,params=params,timeout=(8,25),headers={'User-Agent':'FPL-Vortex-Analytics/2.0'})
    r.raise_for_status(); return r.json()

def model_snapshot(folder,gw=None,now=None,live=None):
    folder=Path(folder); m=load(folder/'manifest.json'); raw=load(folder/'player_gameweek_forecast.json')
    mgw=int(m['gameweek']); stamp=dt(m['forecast_timestamp']); deadline=dt(m['deadline_time'])
    if not m.get('is_pre_deadline') or stamp>=deadline or len(raw)<100 or len({r['player_id'] for r in raw})!=len(raw) or any(r['gameweek']!=mgw for r in raw): raise ValueError('Invalid model snapshot')
    if gw is not None:
        now=now or datetime.now(timezone.utc)
        if mgw!=gw or now>=deadline or not timedelta(0)<=now-stamp<=timedelta(hours=72): raise ValueError('Stale or mismatched model snapshot')
    if live:
        byid={r['id']:r for r in live['elements']}
        raw=[r for r in raw if r['player_id'] in byid and byid[r['player_id']]['code']==r.get('player_code') and byid[r['player_id']]['team']==r['team_id']]
        if len(raw)<100: raise ValueError('Insufficient matching player identities')
    return m,raw

def validate_live(data,fixtures):
    nxt=[x for x in data['events'] if x.get('is_next')]; done=[x['id'] for x in data['events'] if x.get('finished')]
    if len(nxt)!=1 or len(data['teams'])!=20 or len(data['elements'])<100 or len(fixtures)<300: raise ValueError('Incomplete API or ambiguous upcoming GW; prior reports preserved')
    return nxt[0]['id'],max(done,default=0)

def normalized(data=None,model=None):
    forecast={r['player_id']:r for r in (model or [])}
    teams={r['id']:r for r in data['teams']} if data else {}
    source=data['elements'] if data else model or []
    out=[]
    for p in source:
        pid=p['id'] if data else p['player_id']; f=forecast.get(pid); team=teams.get(p['team'],{}) if data else {}; price=num(p.get('now_cost'))/10 if data and num(p.get('now_cost')) is not None else num(p.get('price'))
        xp=num(f.get('gameweek_expected_points')) if f else num(p.get('ep_next')) if data else None
        if xp is not None and xp<0: xp=None
        xg=num(p.get('expected_goals')); xa=num(p.get('expected_assists'))
        change=num(p.get('cost_change_event')); season=num(p.get('cost_change_start')); bought=num(p.get('transfers_in_event')); sold=num(p.get('transfers_out_event'))
        out.append({'id':pid,'name':p['web_name'] if data else p['player_name'],'club':team.get('name') if data else p['team_name'],'short':team.get('short_name') if data else SHORT.get(p['team_name'],p['team_name'][:3].upper()),'team_id':p['team'] if data else p['team_id'],'team_code':team.get('code'),'player_code':p.get('code') if data else p.get('player_code'),'temporary_code':bool(p.get('has_temporary_code',False)),'pos':POSITIONS.get(p['element_type'],'?') if data else p['position'],'price':price,'xpts':xp,'xmin':num(f.get('expected_minutes')) if f else None,'haul':pct(num(f.get('prob_10_plus'))) if f else None,'confidence':pct(num(f.get('player_model_confidence'))) if f else None,'value':xp/price if xp is not None and price and price>0 else None,'source':'Vortex' if f else 'FPL ep_next' if xp is not None else 'Unavailable','owned':num(p.get('selected_by_percent')),'points':num(p.get('total_points')),'form':num(p.get('form')),'xgi':xg+xa if xg is not None and xa is not None else None,'minutes':num(p.get('minutes')),'gw_change':change/10 if change is not None else None,'season_change':season/10 if season is not None else None,'net_transfers':bought-sold if bought is not None and sold is not None else None,'bought':bought,'sold':sold,'availability':p.get('status') if data else None})
    return out

def sort_rows(players,key,eligible=lambda p:True):
    return sorted((p for p in players if p.get(key) is not None and eligible(p)),key=lambda p:(-p[key],p['id']))

def team_form(teams,fixtures):
    rows=[]
    for tid,name in teams.items():
        games=sorted((f for f in fixtures if f.get('finished') and num(f.get('team_h_score')) is not None and num(f.get('team_a_score')) is not None and tid in (f['team_h'],f['team_a'])),key=lambda f:f.get('kickoff_time') or '',reverse=True)[:5]
        w=d=l=gf=ga=cs=0
        for f in games:
            a,b=(f['team_h_score'],f['team_a_score']) if tid==f['team_h'] else (f['team_a_score'],f['team_h_score']); gf+=a; ga+=b; w+=a>b; d+=a==b; l+=a<b; cs+=b==0
        rows.append([name,len(games),w,d,l,gf,ga,3*w+d,cs])
    return [[i+1,*r] for i,r in enumerate(sorted(rows,key=lambda r:(-r[7],-(r[5]-r[6]),-r[5],r[0])))]

def fixture_board(teams,fixtures,gw,model_fdr=None):
    weeks=list(range(gw,min(39,gw+5))); records=[]
    if model_fdr:
        for f in model_fdr:
            records.extend([(f['gameweek'],f['home_team_id'],f['away_team_id'],'H',num(f.get('attack_fdr_home'))),(f['gameweek'],f['away_team_id'],f['home_team_id'],'A',num(f.get('attack_fdr_away')))])
    else:
        for f in fixtures:
            if f.get('finished'): continue
            records.extend([(f.get('event'),f['team_h'],f['team_a'],'H',num(f.get('team_h_difficulty'))),(f.get('event'),f['team_a'],f['team_h'],'A',num(f.get('team_a_difficulty')))])
    rows=[]
    for tid,name in teams.items():
        allf=[]; cells=[]
        for week in weeks:
            fs=[r for r in records if r[0]==week and r[1]==tid]
            bits=[]
            for _,_,opp,venue,v in fs:
                if v is not None: allf.append(v)
                op=teams.get(opp,'?'); bits.append(f'{SHORT.get(op,op[:3].upper())} {venue} · {v:.2f}' if v is not None else f'{SHORT.get(op,op[:3].upper())} {venue} · —')
            cells.append(' / '.join(bits) or 'BLANK')
        rows.append([name,*cells,rnd(sum(allf)/len(allf)) if allf else None,len(allf)])
    rows.sort(key=lambda r:(r[-2] is None,r[-2] if r[-2] is not None else 99,r[0]))
    return ['Rank','Club',*[f'GW{w}' for w in weeks],'Avg FDR','Fixtures'],[[i+1,*r] for i,r in enumerate(rows)]

def latest_locked_gameweek(data, now=None):
    now=now or datetime.now(timezone.utc)
    return max((int(e['id']) for e in data['events'] if e.get('released',True) and e.get('deadline_time') and dt(e['deadline_time'])<=now),default=0)

def elite_reports(players,gw,league_id='314',cache=None,now=None):
    """Independent public FPL endpoints. Current top 100 cohort, latest deadline-passed squads/transfers.
    Daily cache to avoid 200+ requests on every scheduled check. No manager identifiers published.
    """
    league_id=league_id or '314'
    now=now or datetime.now(ET); today=now.astimezone(ET).date().isoformat()
    strict=os.getenv('VORTEX_STRICT')=='1'
    fresh_cache=not strict or (cache and cache.get('collected_at') and timedelta(0)<=now-dt(cache['collected_at'])<=timedelta(minutes=30))
    if fresh_cache and cache and cache.get('gw')==gw and cache.get('date')==today and str(cache.get('league_id'))==str(league_id) and cache.get('sample')==100 and cache.get('schema')==2: return cache
    if not league_id or not gw: return None
    entries=[]
    for page in (1,2):
        r=get(f'leagues-classic/{int(league_id)}/standings/',{'page_standings':page})
        batch=r['standings']['results']
        if len(batch)!=50: raise ValueError('Overall standings page incomplete')
        entries.extend(v['entry'] for v in batch)
    if len(set(entries))!=100: raise ValueError('Standings changed during sampling; retry next check')
    valid={p['id'] for p in players}
    def read(e):
        picks=get(f'entry/{e}/event/{gw}/picks/')['picks']; transfers=get(f'entry/{e}/transfers/')
        if len(picks)!=15 or len({r['element'] for r in picks})!=15 or any(r['element'] not in valid for r in picks): raise ValueError('Incomplete or mismatched squad')
        captains=[r['element'] for r in picks if r.get('is_captain')]
        if len(captains)!=1: raise ValueError('Missing captain identity')
        moves=[(t['element_in'],t['element_out']) for t in transfers if t['event']==gw]
        if any(a not in valid or b not in valid for a,b in moves): raise ValueError('Unmatched transfer identity')
        return picks,captains,moves
    own=collections.Counter(); ins=collections.Counter(); outs=collections.Counter(); starts=collections.Counter(); caps=collections.Counter(); eo=collections.Counter()
    with ThreadPoolExecutor(max_workers=3) as pool:
        for picks,captains,transfers in pool.map(read,entries):
            own.update(r['element'] for r in picks); starts.update(r['element'] for r in picks if r['position']<=11); caps.update(captains)
            for r in picks: eo[r['element']]+=r['multiplier']
            ins.update({a for a,b in transfers}); outs.update({b for a,b in transfers})
    return {'schema':2,'gw':gw,'date':today,'collected_at':now.astimezone(timezone.utc).isoformat(),'league_id':str(league_id),'sample':100,'own':dict(own),'in':dict(ins),'out':dict(outs),'starts':dict(starts),'captains':dict(caps),'eo':dict(eo)}

def panel(title,subtitle,headers,rows,kind='compact',metric=None):
    return {'title':title,'subtitle':subtitle,'headers':headers,'rows':rows,'kind':kind,'metric':metric}

PLAYER_HEADERS=['Rank','Player','Club','Pos','£m','xPts','xMin','10+ %','Confidence %','xPts/£m']
DB_HEADERS=['Player ID','Player','Club','Pos','£m','xPts','xMin','10+ %','Confidence %','xPts/£m','Forecast source','Owned %','Points','Form','xGI','Minutes','GW price Δ','Season price Δ','Net transfers']
def p_row(p,rank): return [rank,p['name'],p['club'],p['pos'],rnd(p['price']),rnd(p['xpts']),rnd(p['xmin'],1),p['haul'],p['confidence'],rnd(p['value'])]
def make_reports(players,fixtures,gw,last,stamp,source,model_fdr=None,elite=None,live=False,elite_gw=None):
    subtitle=f'GW{gw} · {source} · {stamp}'
    teams={p['team_id']:p['club'] for p in players}; report={}
    pbyid={p['id']:p for p in players}
    report['Player Data']=panel('PLAYER DATABASE',subtitle,DB_HEADERS,[[p['id'],p['name'],p['club'],p['pos'],rnd(p['price']),rnd(p['xpts']),rnd(p['xmin'],1),p['haul'],p['confidence'],rnd(p['value']),p['source'],p['owned'],p['points'],p['form'],rnd(p['xgi']),p['minutes'],p['gw_change'],p['season_change'],p['net_transfers']] for p in players],'database')
    strict=os.getenv('VORTEX_STRICT')=='1'
    complete=lambda p: p['source']=='Vortex' and all(p[k] is not None for k in ('price','xpts','xmin','haul','confidence','value')) and 0<=p['haul']<=100 and 0<=p['confidence']<=100 and p['xmin']>=0
    good=lambda p: p['availability'] in (None,'a','d') and ((complete(p) and p['xmin']>=60) if strict else (p['xmin'] is None or p['xmin']>=60))
    picks=[p for pos in POSITIONS.values() for p in sort_rows(players,'xpts',lambda p:p['pos']==pos and good(p))[:3]]
    for title,key,elig in [('Player xPts','xpts',lambda p:True),('Expected Minutes','xmin',lambda p:True),('Haul Potential','haul',lambda p:True),('xPts Value','value',good)]:
        rows=sort_rows(players,key,lambda p:elig(p) and (not strict or complete(p)))[:TOP]; report[title]=panel(title.upper(),subtitle,PLAYER_HEADERS,[p_row(p,i+1) for i,p in enumerate(rows)],metric={'xpts':5,'xmin':6,'haul':7,'value':9}[key])
    report['Transfer Picks']=panel('TRANSFER SHORTLIST',subtitle+' · Three per position; xMin ≥60 where available',PLAYER_HEADERS,[p_row(p,i+1) for i,p in enumerate(picks)],metric=5)
    insights=[]
    for label,key,elig in [('Top xPts','xpts',lambda p:True),('Top value','value',good),('Highest haul chance','haul',lambda p:True),('Highest xMin','xmin',lambda p:True),('Season points leader','points',lambda p:True),('Top recent form','form',lambda p:True),('Top season xGI','xgi',lambda p:True)]:
        ranked=sort_rows(players,key,elig)
        if ranked:
            p=ranked[0]; insights.append([label,p['name'],p['club'],p['pos'],rnd(p['price']),rnd(p[key]),{'xpts':'xPts','value':'xPts/£m','haul':'%','xmin':'minutes','points':'points','form':'form','xgi':'xGI'}[key]])
    report['Insights']=panel('VORTEX INSIGHTS',subtitle,['Insight','Player','Club','Pos','£m','Metric','Unit'],insights,metric=5)
    report['Team Form - Last 5']=panel('TEAM FORM · LAST 5',f'Completed league matches only · through GW{last} · {stamp}',['Rank','Club','Played','W','D','L','GF','GA','Pts','CS'],team_form(teams,fixtures),metric=8)
    h,r=fixture_board(teams,fixtures,gw,model_fdr); report['Fixture Difficulty']=panel('FIXTURE DIFFICULTY',f'GW{gw} onwards · {"Vortex attack" if model_fdr else "Official FPL"} FDR · lower is easier · {stamp}',h,r,metric=len(h)-2)
    team_rows=list({p['team_id']:{'id':p['team_id'],'name':p['club'],'code':p.get('team_code')} for p in players}.values())
    try:
        check=fixture_check(team_rows,fixtures,gw)
    except (ValueError,KeyError,TypeError) as exc:
        print('Day 3 fixture data unavailable:',exc); check=None
    report['Fixture Difficulty']['day3_fixture']=check
    report['Fixture Difficulty']['day3_stamp']=stamp
    report['Price Watch']=panel('PRICE WATCH',f'Official FPL · confirmed GW changes and net transfers · {stamp}',PRICE_HEADERS,price_rows(players),kind='price_watch',metric=5)
    own=[]; transfer=[]; e_note='Independent top 100 data unavailable — do not post'
    locked=elite_gw if elite_gw is not None else last
    if elite and elite.get('sample')==100 and elite.get('gw')==locked:
        e_note=f'Current overall top 100 · GW{locked} revealed · collected {elite["date"]} · n=100'
        if strict and elite.get('collected_at'): e_note+=' · '+dt(elite['collected_at']).astimezone(ET).strftime('%d %b %Y, %I:%M:%S %p ET')
        if live and elite['date']!=datetime.now(ET).date().isoformat(): e_note+=' · cached (refresh failed)'
        counts={int(k):v for k,v in elite['own'].items()}; ins={int(k):v for k,v in elite['in'].items()}; outs={int(k):v for k,v in elite['out'].items()}
        starts={int(k):v for k,v in elite.get('starts',{}).items()}; caps={int(k):v for k,v in elite.get('captains',{}).items()}; eo={int(k):v for k,v in elite.get('eo',{}).items()}
        own=[[i+1,pbyid[k]['name'],pbyid[k]['club'],pbyid[k]['pos'],n,pbyid[k]['owned'],starts.get(k,0),caps.get(k,0),eo.get(k,0)] for i,(k,n) in enumerate(sorted(((k,n) for k,n in counts.items() if k in pbyid),key=lambda x:(-x[1],x[0]))[:TOP])]
        buys=sorted((k for k in ins if k in pbyid and ins[k]>0),key=lambda k:(-ins[k],k))[:6]
        sells=sorted((k for k in outs if k in pbyid and outs[k]>0),key=lambda k:(-outs[k],k))[:6]
        changes=list(dict.fromkeys(buys+sells))
        transfer=[[i+1,pbyid[k]['name'],pbyid[k]['club'],pbyid[k]['pos'],ins.get(k,0),outs.get(k,0),ins.get(k,0)-outs.get(k,0),100] for i,k in enumerate(changes)]
        if not changes: e_note+=' · no transfers recorded'
    report['Top 100 Template']=panel('TOP 100 · TEMPLATE',e_note,['Rank','Player','Club','Pos','Owned %','All FPL %','XI %','Captain %','EO %'],own,metric=4)
    report['Top 100 Transfers']=panel('TOP 100 · TRANSFERS',e_note,['Rank','Player','Club','Pos','Bought','Sold','Net','Sample n'],transfer,metric=6)
    if strict:
        ranked=sort_rows(players,'confidence',complete)[:TOP]
        report['Model Confidence']=panel('MODEL CONFIDENCE',subtitle,PLAYER_HEADERS,[p_row(p,i+1) for i,p in enumerate(ranked)],metric=8)
    workbook_sheets=WORKBOOK_SHEETS if strict else SHEETS
    report['Start Here']=panel('FPL VORTEX · COMMAND CENTRE',subtitle,['Section','Coverage','Status'],[[s,f'{len(report[s]["rows"])} rows',('Ready' if live else 'Archived snapshot') if report[s]['rows'] else 'Unavailable — do not post'] for s in workbook_sheets[1:]],metric=2)
    return {s:report[s] for s in workbook_sheets}

def font(size,bold=False): return ImageFont.truetype('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf',size)
def display(v): return '—' if v is None else str(v)
def fit_text(draw, text, x,y, width,size=24,fill='white',bold=False):
    text=display(text); f=font(size,bold)
    while draw.textlength(text,font=f)>width and size>14: size-=1; f=font(size,bold)
    if draw.textlength(text,font=f)>width:
        while text and draw.textlength(text+'…',font=f)>width: text=text[:-1]
        text+='…'
    draw.text((x,y),text,font=f,fill=fill,anchor='lm')

CDN='https://resources.premierleague.com/'

def media_sources(kind,code):
    code=int(code)
    if kind=='club':
        return [f'{CDN}premierleague25/badges/{code}.svg',f'{CDN}premierleague/badges/70/t{code}.png']
    return [f'{CDN}premierleague25/photos/players/110x140/{code}.png',f'{CDN}premierleague/photos/players/110x140/p{code}.png']

def fetch_media(players, portrait_keys=None, cache_dir=None, required_portraits=()):
    """Use stable official club/player codes; never season-specific element IDs.
    Cache successful decoded images only; on failure leave a text-only label.
    """
    cache_dir=Path(cache_dir or ROOT/'.media-cache'); cache_dir.mkdir(parents=True,exist_ok=True)
    def get_image(item):
        key,code=item; kind=key[0]; target=cache_dir/f'{kind}-{int(code)}.png'
        try:
            if target.exists():
                with Image.open(target) as im: return key,im.convert('RGBA')
        except (OSError,ValueError): target.unlink(missing_ok=True)
        for url in media_sources(kind,code):
            try:
                r=requests.get(url,timeout=(4,8),headers={'User-Agent':'Mozilla/5.0'}); r.raise_for_status()
                raw=r.content
                if len(raw)>2_000_000: continue
                if url.endswith('.svg'):
                    import cairosvg
                    raw=cairosvg.svg2png(bytestring=raw,output_width=100,output_height=100)
                with Image.open(io.BytesIO(raw)) as src:
                    im=src.convert('RGBA'); im.thumbnail((100,100))
                if im.width<10 or im.height<10: continue
                tmp=target.with_suffix('.tmp'); im.save(tmp,format='PNG'); tmp.replace(target)
                return key,im
            except (requests.RequestException,OSError,ValueError,ImportError): continue
            except Exception as e: print('Media decode failed:',kind,code,type(e).__name__)
        return key,None
    codes={('club',p['club']):p['team_code'] for p in players if p.get('team_code')}
    enabled=os.getenv('PLAYER_IMAGES','').lower() not in ('0','false','no','off')
    codes.update({('player',p['name'],p['club']):p['player_code'] for p in players if p.get('player_code') and not p.get('temporary_code') and ((p['name'],p['club']) in required_portraits or (enabled and (portrait_keys is None or (p['name'],p['club']) in portrait_keys)))})
    with ThreadPoolExecutor(max_workers=5) as pool: result=dict(pool.map(get_image,codes.items()))
    print(f'Media: {sum(v is not None for v in result.values())}/{len(result)} assets available')
    return result

def social_panel(p):
    if p['kind']!='database': return p
    # Full raw database remains searchable in workbook. No unreadable 675-row image.
    rows=sorted((r for r in p['rows'] if r[5] is not None),key=lambda r:(-r[5],r[0]))[:TOP]
    return panel('PLAYER DATA · SNAPSHOT',p['subtitle']+f' · 12 of {len(p["rows"])} players, full data in workbook',p['headers'][:10],[r[:10] for r in rows],metric=5)

def graphic(path,p,media=None,*,allow_incomplete_preview=False):
    if p.get('day3_fixture') is not None or p['title']=='FIXTURE DIFFICULTY':
        render_publishable(path,p.get('day3_fixture') or {},ROOT/'.media-cache'); return
    if p['kind']=='price_watch':
        render_price_watch(path,p,media,ROOT/'assets',allow_incomplete_preview=allow_incomplete_preview); return
    from design_system.theme import enabled, palette
    theme = palette() if enabled() else {}
    p=social_panel(p); media=media or {}; rows=p['rows']; headers=p['headers']; im=Image.new('RGB',(1600,1120),theme.get('canvas_primary','#0b0823')); d=ImageDraw.Draw(im)
    d.rounded_rectangle((12,12,1588,1108),radius=28,outline=theme.get('primary_accent','#883eff'),width=4)
    logo=Image.open(ROOT/'assets/logo.png').convert('RGB'); logo.thumbnail((350,95)); im.paste(logo,(32,25)); fit_text(d,p['title'],410,57,1145,46,bold=True); fit_text(d,p['subtitle'],410,111,1145,21,theme.get('secondary','#d6c9ff'))
    weights=[2.8 if h=='Player' else 2.5 if h=='Club' else 2.25 if h in ('Section','Insight') else 1.4 if h in ('Status','Coverage','Forecast source') or h.startswith('GW') else .8 if h=='Rank' else 1 for h in headers]; scale=1520/sum(weights); widths=[w*scale for w in weights]; xs=[40];
    for w in widths[:-1]: xs.append(xs[-1]+w)
    d.rounded_rectangle((32,157,1568,214),radius=12,fill=theme.get('elevated_surface','#5425a8'))
    for x,w,h in zip(xs,widths,headers): fit_text(d,h,x+8,185,w-12,23,bold=True)
    if not rows: fit_text(d,'NO VERIFIED DATA — DO NOT POST',130,510,1340,44,theme.get('secondary','#d6c9ff'),True)
    row_h=min(62,790/max(1,len(rows))); club_idx=headers.index('Club') if 'Club' in headers else None
    for i,row in enumerate(rows):
        y=225+i*row_h; d.rounded_rectangle((32,y,1568,y+row_h-4),radius=7,fill=theme.get('card_surface','#191534') if i%2==0 else theme.get('elevated_surface','#231c45'))
        for j,(x,w,v) in enumerate(zip(xs,widths,row)):
            image=None
            if headers[j]=='Club': image=media.get(('club',v))
            if headers[j]=='Player' and club_idx is not None: image=media.get(('player',v,row[club_idx]))
            shift=0
            if image and row_h>=28:
                image=image.copy(); image.thumbnail((min(54,int(row_h-6)),min(54,int(row_h-6)))); im.paste(image,(int(x+5),int(y+(row_h-image.height)/2)),image); shift=image.width+6
            fit_text(d,v,x+8+shift,y+row_h/2,w-12-shift,24 if len(rows)<=12 else 20,theme.get('primary_accent','#b6ff65') if j==p['metric'] else 'white',j==p['metric'])
    fit_text(d,'STAY UPDATED · Follow for daily FPL insights!',40,1055,850,24,theme.get('primary_accent','#b6ff65'),True); footer=Image.open(ROOT/'assets/footer.png').convert('RGB'); footer.thumbnail((630,72)); im.paste(footer,(930,1023)); im.save(path)

def write_workbook(path,reports):
    """XlsxWriter is the dependency used by the standalone GitHub runner."""
    import xlsxwriter
    with xlsxwriter.Workbook(str(path),{'strings_to_formulas':False,'strings_to_urls':False}) as w:
        title=w.add_format({'bg_color':'#130D30','font_color':'white','font_size':22,'bold':True,'valign':'vcenter'}); sub=w.add_format({'bg_color':'#241947','font_color':'#D6C9FF','valign':'vcenter'}); head=w.add_format({'bg_color':'#5425A8','font_color':'white','bold':True,'valign':'vcenter'}); footer=w.add_format({'bg_color':'#130D30','font_color':'#B6FF65','bold':True,'valign':'vcenter'}); body=[w.add_format({'bg_color':c,'font_color':'white','valign':'vcenter'}) for c in ('#191534','#231C45')]
        for name,p in reports.items():
            s=w.add_worksheet(name); s.hide_gridlines(2); n=len(p['headers']); s.set_row(0,48); logo_cols=2 if n>=6 else 1; s.merge_range(0,logo_cols,0,n-1,p['title'],title) if n-logo_cols>1 else s.write(0,logo_cols,p['title'],title); s.write(0,0,'',title); s.insert_image(0,0,str(ROOT/'assets/logo.png'),{'x_scale':.45,'y_scale':.45,'x_offset':4,'y_offset':4,'object_position':1}); s.set_row(1,24); s.merge_range(1,0,1,n-1,p['subtitle'],sub)
            offset=0
            if name=='Fixture Difficulty':
                check=p.get('day3_fixture') or {}; offset=8
                s.merge_range(3,0,3,n-1,'DAY 3 · FIXTURE CHECK | LOWER OFFICIAL FDR FIRST',head)
                s.merge_range(4,0,4,n-1,'Upcoming GW'+str(check.get('gameweek','—'))+' · '+str(p.get('day3_stamp',''))+' · Official FPL API (separate from planning matrix)',sub)
                for j,line in enumerate(check.get('lines',[])[:5]):
                    s.set_row(5+j,24); s.merge_range(5+j,0,5+j,n-1,line,body[j%2])
                if not check.get('lines'): s.merge_range(5,0,5,n-1,'No verified official difficulty for the Day 3 graphic',sub)
                s.merge_range(10,0,10,n-1,'FIVE-GAMEWEEK PLANNING MATRIX · separate rating source as labeled above',head)
            s.write_row(3+offset,0,p['headers'],head); s.set_row(3+offset,23)
            for i,h in enumerate(p['headers']): s.set_column(i,i,29 if h in ('Player','Club','Insight','Section','Status','Net GW transfers') else 15 if h.startswith('GW') or h in ('Coverage','Forecast source','Predicted %','Progress %','Net / hr') else 12)
            for i,r in enumerate(p['rows']): s.set_row(i+4+offset,20 if p['kind']=='database' else 24); s.write_row(i+4+offset,0,r,body[i%2])
            if not p['rows']: s.merge_range(4+offset,0,4+offset,n-1,'NO VERIFIED DATA — DO NOT POST',sub)
            if p['kind']=='database': s.autofilter(3,0,3+len(p['rows']),n-1); s.freeze_panes(4,0)
            else:
                end=max(5,len(p['rows'])+5)+offset; s.merge_range(end,0,end,n-1,'FPL VORTEX · Follow for daily insights · Forecasts are estimates',footer); s.set_row(end+1,30); s.insert_image(end+1,0,str(ROOT/'assets/footer.png'),{'x_scale':.55,'y_scale':.55,'object_position':1}); s.set_landscape(); s.set_paper(9); s.fit_to_pages(1,1); s.print_area(0,0,end+1,n-1); s.set_margins(.2,.2,.2,.2)

def slug(name): return re.sub(r'[^a-z0-9]+','_',name.lower()).strip('_')

def media_keys(reports):
    return {(r[p['headers'].index('Player')],r[p['headers'].index('Club')]) for p0 in reports.values() for p in [social_panel(p0)] if 'Player' in p['headers'] and 'Club' in p['headers'] for r in p['rows']}

def media_complete(players, reports, cache_dir=None):
    cache_dir=Path(cache_dir or ROOT/'.media-cache')
    keys=media_keys(reports); codes={('club',p['team_code']) for p in players if p.get('team_code')}
    if os.getenv('PLAYER_IMAGES','').lower() not in ('0','false','no','off'):
        codes.update(('player',p['player_code']) for p in players if p.get('player_code') and not p.get('temporary_code') and (p['name'],p['club']) in keys)
    return all((cache_dir/f'{kind}-{int(code)}.png').is_file() for kind,code in codes)

def generate(out,reports,gw,players,live=False,write_xlsx=True):
    out=Path(out); g=out/'Graphics'; g.mkdir(parents=True,exist_ok=True)
    if write_xlsx: write_workbook(out/'FPL-Vortex.xlsx',reports)
    keys=media_keys(reports); required={(r[1],r[2]) for r in reports['Price Watch']['rows']}
    media=fetch_media(players,keys,required_portraits=required) if live else {}
    for name,p in reports.items():
        if name not in SHEETS: continue  # Confidence is workbook-only; included in existing xPts artwork.
        key=slug(name)
        if name=='Price Watch':
            missing=missing_price_media(p,media)
            if missing or not p['rows'] or not live:
                # Remove the public fixed-name image so stale/unverified graphics cannot be posted.
                (g/(key+'.png')).unlink(missing_ok=True)
                write_caption(g,key,name,gw,p,reason='Price Watch requires all player portraits and club crests; '+('; '.join(missing) if missing else 'no current verified rows'))
                print('Price Watch PNG withheld:',missing or 'no current verified rows')
                continue
        if name=='Fixture Difficulty':
            try:
                if not live: raise ValueError('Archived snapshot; not publishable')
                graphic(g/(key+'.png'),p,media)
            except (OSError,ValueError,RuntimeError,requests.RequestException) as exc:
                (g/(key+'.png')).unlink(missing_ok=True)
                write_caption(g,key,name,gw,p,reason='Day 3 Fixture Check withheld: '+str(exc))
                print('Fixture Difficulty PNG withheld:',exc); continue
        else:
            graphic(g/(key+'.png'),p,media)
        write_caption(g,key,name,gw,p,reason='Archived snapshot; review freshness' if not live else 'No verified data' if not p['rows'] else 'Cached elite data; check freshness' if name.startswith('Top 100') and 'refresh failed' in p['subtitle'] else None)
    (out/'analytics.json').write_text(json.dumps({'gameweek':gw,'sheets':reports,'render_version':8},ensure_ascii=False,sort_keys=True,indent=2),encoding='utf-8')

def main():
    a=argparse.ArgumentParser(); a.add_argument('--output',default='output'); a.add_argument('--snapshot-only'); a.add_argument('--model-dir'); a.add_argument('--no-xlsx',action='store_true'); args=a.parse_args(); out=Path(args.output); live=not args.snapshot_only; elite=None; mfdr=None; elite_gw=None; m=None; strict=os.getenv('VORTEX_STRICT')=='1'
    if strict and (not live or not args.model_dir): raise ValueError('Strict refresh requires a current real model directory; no archived seed or official-only fallback.')
    if not live:
        folder=Path(args.snapshot_only); m,model=model_snapshot(folder); gw=m['gameweek']; stamp=dt(m['forecast_timestamp']).astimezone(ET).strftime('%d %b %Y, %I:%M %p ET'); players=normalized(model=model); fixtures=load(folder/'fixtures_raw.json'); mfdr=load(folder/'team_fdr.json') if (folder/'team_fdr.json').exists() else None; last=max((f['event'] for f in fixtures if f.get('finished') and f.get('event')),default=0); source='Archived Vortex forecast'
    else:
        data=get('bootstrap-static/'); fixtures=get('fixtures/'); gw,last=validate_live(data,fixtures); model=None; retrieved_at=datetime.now(timezone.utc).isoformat(); stamp=dt(retrieved_at).astimezone(ET).strftime('%d %b %Y, %I:%M:%S %p ET'); source='Official FPL ep_next (Vortex unavailable)'
        if args.model_dir:
            try:
                m,model=model_snapshot(args.model_dir,gw,live=data);
                if strict and not timedelta(0)<=datetime.now(timezone.utc)-dt(m['forecast_timestamp'])<=timedelta(minutes=45): raise ValueError('Model forecast older than 45 minutes')
                source='Vortex where identity-matched; otherwise official FPL ep_next'; stamp += ' · model '+dt(m['forecast_timestamp']).astimezone(ET).strftime('%d %b %I:%M %p ET'); f=Path(args.model_dir)/'team_fdr.json'; mfdr=load(f) if f.exists() else None
            except (OSError,ValueError,KeyError,TypeError) as e:
                if strict: raise
                print('Model fallback:',e); model=None; mfdr=None
        players=normalized(data,model);
        state_path=out/'price_flow_state.json'; prev=load(state_path) if state_path.exists() else None
        flow_window=f'{data["events"][0]["deadline_time"]}:{gw}'
        state=rate_state(players,flow_window,prev); out.mkdir(parents=True,exist_ok=True); state_path.write_text(json.dumps(state,sort_keys=True),encoding='utf-8')
        league=os.getenv('FPL_OVERALL_LEAGUE_ID') or '314'; elite_gw=latest_locked_gameweek(data); cache=load(out/'elite_cache.json') if (out/'elite_cache.json').exists() else None
        try: elite=elite_reports(players,elite_gw,league,cache)
        except (requests.RequestException,ValueError,KeyError,TypeError) as e: print('Elite sample unavailable:',e); elite=cache if cache and cache.get('gw')==elite_gw and cache.get('schema')==2 and str(cache.get('league_id'))==str(league) else None
    if strict and (not elite or not elite.get('collected_at') or not timedelta(0)<=datetime.now(timezone.utc)-dt(elite['collected_at'])<=timedelta(minutes=45)): raise ValueError('Elite data missing or older than 45 minutes')
    reports=make_reports(players,fixtures,gw,last,stamp,source,mfdr,elite,live,elite_gw)
    if not live:
        seed=Path(args.snapshot_only)/'day3_official_gw13.json'
        if seed.exists():
            archived=load(seed)
            if archived['next_gameweek']==gw:
                p=reports['Fixture Difficulty']; p['day3_fixture']=fixture_check(archived['teams'],archived['fixtures'],gw); p['day3_stamp']='Archived official API · '+archived['retrieved_date']
    if strict and not m.get('production_flags',{}).get('phase10_decision_release_ready'):
        reports['Transfer Picks']['subtitle']+=' · RESEARCH ONLY: original model release gate closed'
    if live: reports['Price Watch']['subtitle']=f'Official FPL API · upcoming GW{gw} · retrieved '+datetime.now(ET).strftime('%d %b %Y, %I:%M %p ET')
    payload={'gameweek':gw,'sheets':reports,'render_version':8}; manifest=out/'analytics.json'
    if manifest.exists() and (not live or media_complete(players,reports)) and load(manifest)==payload and all((out/'Graphics'/(slug(n)+'.png')).exists() for n in reports) and (args.no_xlsx or (out/'FPL-Vortex.xlsx').exists()): print('Unchanged report; preserving files'); return
    out.mkdir(parents=True,exist_ok=True); generate(out,reports,gw,players,live,not args.no_xlsx)
    if strict:
        payload=load(out/'analytics.json'); payload.update({'retrieved_at':retrieved_at,'model_forecast_at':m['forecast_timestamp'],'elite_collected_at':elite['collected_at'],'model_gameweek':m['gameweek'],'model_production_flags':m.get('production_flags',{}),'model_snapshot_id':m.get('snapshot_id'),'model_provenance':load(Path(args.model_dir)/'producer_receipt.json') if (Path(args.model_dir)/'producer_receipt.json').exists() else None}); manifest.write_text(json.dumps(payload,ensure_ascii=False,sort_keys=True,indent=2),encoding='utf-8')
    if elite: (out/'elite_cache.json').write_text(json.dumps(elite,sort_keys=True),encoding='utf-8')
if __name__=='__main__': main()
