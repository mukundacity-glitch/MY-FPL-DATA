"""Reference-inspired two-panel white Price Watch. No fabricated price predictions."""
from __future__ import annotations
from datetime import datetime,timezone
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
import math

HEADERS=['Move','Player','Club','Pos','£m','GW Δ','Season Δ','Net GW transfers','Status','Net / hr','Trend','Progress %','Predicted %']
W,H=2560,1600
GREEN='#087848'; RED='#BF1748'; INK='#251335'; MUTED='#5F586B'; LINE='#E6E3EB'; WHITE='#FFFFFF'

def rate_state(players,window,previous=None,now=None):
    """Calculate observed net transfers/hour only across comparable cumulative counters."""
    now=now or datetime.now(timezone.utc)
    current={str(p['player_code']):[p.get('bought'),p.get('sold')] for p in players if p.get('player_code') and p.get('bought') is not None and p.get('sold') is not None}
    rates={}
    if previous and previous.get('window')==window:
        try: hours=(now-datetime.fromisoformat(previous['captured_at'])).total_seconds()/3600
        except (ValueError,TypeError,KeyError): hours=0
        if 0.1<=hours<=6:
            for k,(b,s) in current.items():
                old=previous.get('players',{}).get(k)
                if old and len(old)==2 and b>=old[0] and s>=old[1]: rates[k]=round(((b-old[0])-(s-old[1]))/hours)
    for p in players: p['net_per_hr']=rates.get(str(p.get('player_code')))
    return {'window':window,'captured_at':now.isoformat(),'players':current}

def price_rows(players):
    pool=[p for p in players if p.get('gw_change') is not None and p.get('price') is not None]
    up=sorted((p for p in pool if p['gw_change']>0),key=lambda p:(-p['gw_change'],-(p.get('net_transfers') or 0),p['id']))[:8]
    down=sorted((p for p in pool if p['gw_change']<0),key=lambda p:(p['gw_change'],p.get('net_transfers') or 0,p['id']))[:8]
    # Fill only with unambiguous same-direction transfer activity; never label as confirmed.
    up+=sorted((p for p in pool if p['gw_change']==0 and (p.get('net_transfers') or 0)>0),key=lambda p:(-p['net_transfers'],p['id']))[:8-len(up)]
    down+=sorted((p for p in pool if p['gw_change']==0 and (p.get('net_transfers') or 0)<0),key=lambda p:(p['net_transfers'],p['id']))[:8-len(down)]
    result=[]
    for label,ps in [('UP',up),('DOWN',down)]:
        for p in ps:
            flow=p.get('net_transfers'); rate=p.get('net_per_hr'); delta=p['gw_change']
            trend='Up' if flow is not None and flow>0 else 'Down' if flow is not None and flow<0 else 'Flat' if flow==0 else '—'
            status=('Confirmed rise' if delta>0 else 'Confirmed fall') if delta else 'Transfer activity'
            result.append([label,p['name'],p['club'],p['pos'],p['price'],delta,p.get('season_change'),flow,status,rate,trend,None,None])
    return result

def f(size,b=False):return ImageFont.truetype('DejaVuSans-Bold.ttf' if b else 'DejaVuSans.ttf',size)
def t(d,xy,text,size=24,color=INK,b=False,anchor='lm',width=None):
    text=str(text); ft=f(size,b)
    if width is not None:
        while d.textlength(text,font=ft)>width and size>15: size-=1;ft=f(size,b)
        if d.textlength(text,font=ft)>width:
            while text and d.textlength(text+'…',font=ft)>width:text=text[:-1]
            text+='…'
    d.text(xy,text,font=ft,fill=color,anchor=anchor)
def money(v): return '—' if v is None else f'£{v:.1f}m'
def signed(v,precision=1):return '—' if v is None else f'{v:+.{precision}f}'
def count(v):
    if v is None:return '—'
    return f'{v/1000:+,.1f}k' if abs(v)>=1000 else f'{v:+,.0f}'
def paste(im,asset,xy,box):
    if asset is None:return False
    a=asset.convert('RGBA').copy();a.thumbnail(box,Image.Resampling.LANCZOS)
    im.paste(a,(int(xy[0]+(box[0]-a.width)/2),int(xy[1]+(box[1]-a.height)/2)),a);return True

def missing_media(report, media):
    """Every displayed player needs both a decoded portrait and a club crest."""
    missing=[]
    for row in report['rows']:
        name,club=row[1:3]
        for key in (('player',name,club),('club',club)):
            asset=media.get(key)
            if not isinstance(asset,Image.Image) or min(asset.size)<10 or asset.convert('RGBA').getchannel('A').getbbox() is None:
                missing.append(f'{name} ({club}): {key[0]}')
    return sorted(set(missing))

def render(path,report,media=None,assets=None,*,allow_incomplete_preview=False):
    media=media or {}; assets=Path(assets or Path(__file__).parent/'assets')
    missing=missing_media(report,media)
    if not allow_incomplete_preview and (missing or not report['rows']):
        raise ValueError('Price Watch PNG withheld: '+('; '.join(missing) if missing else 'no verified player rows'))
    im=Image.new('RGB',(W,H),'#F3F1F6');d=ImageDraw.Draw(im)
    d.rounded_rectangle((26,26,W-26,H-26),radius=32,fill=WHITE,outline='#DAD5E3',width=2)
    d.rounded_rectangle((54,48,418,142),radius=12,fill='#343B4F')
    with Image.open(assets/'logo.png') as logo:paste(im,logo,(59,51),(354,88))
    t(d,(454,83),'PRICE WATCH',54,INK,True); t(d,(456,131),'CONFIRMED MOVEMENTS  /  TRANSFER PRESSURE',24,MUTED,True)
    t(d,(W-65,79),'FPL VORTEX  •  DATA LAB',24,INK,True,'rm');t(d,(W-65,126),'OFFICIAL FPL API  |  30-MIN CHECK DESIGN',21,MUTED,False,'rm')
    d.line((56,163,W-56,163),fill=LINE,width=3)
    t(d,(62,188),('PREVIEW ONLY — DO NOT POST · ' if allow_incomplete_preview else '')+report['subtitle'],23,MUTED,width=W-120)
    rows=report['rows']; mx=max((abs(r[7]) for r in rows if r[7] is not None),default=1) or 1
    # Each half has eight fixed rows, using the same comparison scale for transfer bars.
    for side,x,accent,pale in [('UP',56,GREEN,'#E7F6EE'),('DOWN',1294,RED,'#FCECF0')]:
        section=[r for r in rows if r[0]==side][:8]; right=x+1210
        d.rounded_rectangle((x,226,right,1384),radius=20,fill=WHITE,outline=LINE,width=2)
        d.rounded_rectangle((x+2,228,right-2,307),radius=18,fill=pale)
        t(d,(x+24,266),'↑  PRICE RISERS' if side=='UP' else '↓  PRICE FALLERS',34,accent,True)
        t(d,(right-24,266),f'{sum(bool(r[5]) for r in section)} confirmed  |  {len(section)}/8 listed',21,accent,True,'rm')
        # Player, status, price, hourly, trend, net activity, prediction
        cols=[16,252,464,600,716,824,1085]
        for dx,label in zip(cols,['PLAYER','STATUS','PRICE / Δ','NET / HR','TREND','GW NET FLOW','PRED.']):t(d,(x+dx,337),label,18,MUTED,True,width=240 if dx==16 else 180)
        d.line((x+12,363,right-12,363),fill=LINE,width=2)
        for i in range(8):
            y=365+i*125
            if i%2==0:d.rectangle((x+2,y,right-2,y+123),fill='#FAF9FC')
            d.line((x+12,y+124,right-12,y+124),fill=LINE,width=1)
            if i>=len(section):
                t(d,(x+25,y+61),'No verified player for this slot',23,MUTED);continue
            r=section[i]; _,name,club,pos,price,delta,season,flow,status,rate,trend,progress,pred=r
            # Portrait and crest use official IDs from the caller's media cache. Text fallback avoids fake photos.
            d.rounded_rectangle((x+13,y+18,x+80,y+102),radius=12,fill='#EEEAF4')
            if not paste(im,media.get(('player',name,club)),(x+14,y+18),(65,84)):
                t(d,(x+46,y+59),''.join(w[0] for w in name.split() if w)[:2].upper(),23,'#766884',True,'mm')
            crest=media.get(('club',club)); has_crest=paste(im,crest,(x+85,y+67),(27,27))
            t(d,(x+85,y+40),name,24,INK,True,width=160)
            t(d,(x+(115 if has_crest else 85),y+81),f'{club} · {pos}',17,MUTED,width=158 if not has_crest else 130)
            d.rounded_rectangle((x+248,y+31,x+450,y+89),radius=10,fill=pale if delta else '#EEEAF4')
            t(d,(x+349,y+60),status,20,accent if delta else MUTED,True,'mm',192)
            t(d,(x+464,y+42),money(price),25,INK,True,width=126)
            t(d,(x+464,y+84),('—' if delta is None else f'{delta:+.1f}m'),23,accent if delta else MUTED,True,width=126)
            rate_color=GREEN if rate and rate>0 else RED if rate and rate<0 else MUTED
            t(d,(x+600,y+61),count(rate),22,rate_color,True,width=107)
            flow_color=GREEN if flow and flow>0 else RED if flow and flow<0 else MUTED
            t(d,(x+716,y+61),('↑ ' if trend=='Up' else '↓ ' if trend=='Down' else '')+trend,22,flow_color,True,width=102)
            t(d,(x+824,y+43),count(flow),25,flow_color,True,width=244)
            d.rounded_rectangle((x+824,y+76,x+1067,y+91),radius=7,fill='#E7E5EB')
            bar=round(243*abs(flow or 0)/mx)
            if bar:d.rounded_rectangle((x+824,y+76,x+824+max(5,bar),y+91),radius=7,fill=flow_color)
            t(d,(x+1145,y+61),'—' if pred is None else f'{pred:+.1f}%',25,MUTED,True,'mm')
    t(d,(64,1418),'READ THE BOARD',21,INK,True)
    t(d,(64,1450),'GW net flow bars use the largest absolute net transfer count shown; they are NOT price-change progress.',23,MUTED,width=W-128)
    t(d,(64,1483),'Per-hour net flow requires two matching API snapshots. FPL does not publish price thresholds or prediction percentages.',23,MUTED,width=W-128)
    d.line((64,1508,W-64,1508),fill=LINE,width=2)
    t(d,(64,1546),'FPL VORTEX   •   FOLLOW FOR DAILY INSIGHTS',23,INK,True)
    with Image.open(assets/'footer.png') as foot:paste(im,foot,(W-750,1518),(684,64))
    path=Path(path); tmp=path.with_suffix('.tmp'); im.save(tmp,format='PNG',optimize=True); tmp.replace(path)
