"""Vendored Day 3 FIXTURE CHECK card (linked main, commit ecb350834cabb593ef134288659590aec6837160).
Source: day3/assemble_video.py (_fixture_board, render_graphic, helpers),
vortex/football_identity.py (full_club_name), day3/prepare_assets.py (template B).
Additional safety: reject missing official ratings; authenticate original artwork; keep
approximate local previews out of the publication path.
"""
from __future__ import annotations
import hashlib, math, os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import requests

SOURCE_SHA='ecb350834cabb593ef134288659590aec6837160'
SOURCE_URL=f'https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/blob/{SOURCE_SHA}/day3/assemble_video.py'
TEMPLATE_URL='https://raw.githubusercontent.com/mukundacity-glitch/FPL-SHORTS-1/main/file_000000000bac81f99f529f38efcd282a.png'
TEMPLATE_BLOB='7e0c74351835a7b36c84e062937ea2076068ed34'
WIDTH,HEIGHT=1920,1080
CARD_PANEL=(105,255,1815,895)
PROGRESS_BOX=(165,866,1755,874)
SCENE_INDEX=5
SCENE_ACCENTS=((153,215,197),(169,202,231),(225,197,132),(231,173,183),(153,215,197),(205,181,230),(169,202,231),(225,197,132),(153,215,197),(205,181,230))
_FULL_CLUB_NAMES={1:('Man Utd','Manchester United'),2:('Leeds','Leeds United'),4:('Newcastle','Newcastle United'),6:('Spurs','Tottenham Hotspur'),17:("Nott'm Forest",'Nottingham Forest'),21:('West Ham','West Ham United'),36:('Brighton','Brighton & Hove Albion'),39:('Wolves','Wolverhampton Wanderers'),43:('Man City','Manchester City')}

def full_club_name(team,canonical_name=None,*,speech=False):
    canonical=(canonical_name or team.get('name') or '').strip()
    override=_FULL_CLUB_NAMES.get(team.get('code'))
    if override and canonical.casefold()==override[0].casefold(): canonical=override[1]
    full=team.get('full_name') or canonical
    name=(team.get('speech_name') or full) if speech else full
    if not name or name.casefold()==str(team.get('short') or '').casefold(): raise ValueError(f"Unresolved full name for club {team.get('id')}")
    return name.replace('&','and') if speech else name

def fixture_check(teams, fixtures, gw):
    """Day 3's next-GW official FDR, average across doubles, name tie break, top five."""
    by_id={int(t['id']):full_club_name(t,speech=True) for t in teams}
    bucket={}; seen=set()
    for f in fixtures:
        if f.get('event')!=gw or f.get('finished'): continue
        fid=f.get('id')
        if fid is not None:
            if fid in seen: raise ValueError('Duplicate fixture identity')
            seen.add(fid)
        home_id,away_id=int(f['team_h']),int(f['team_a'])
        if home_id not in by_id or away_id not in by_id: raise ValueError('Unmatched fixture identity')
        home,away=by_id[home_id],by_id[away_id]
        try: h,a=float(f['team_h_difficulty']),float(f['team_a_difficulty'])
        except (KeyError,TypeError,ValueError) as e: raise ValueError('Official FDR missing; cannot reproduce Day 3') from e
        if not all(math.isfinite(v) and 1<=v<=5 for v in (h,a)): raise ValueError('Invalid official FDR')
        bucket.setdefault(home_id,[]).append((h,f'{home} v {away} (H)'))
        bucket.setdefault(away_id,[]).append((a,f'{away} at {home} (A)'))
    ranked=sorted((sum(x[0] for x in matches)/len(matches),by_id[tid],matches) for tid,matches in bucket.items())
    rows=[[i+1,name,', '.join(x[1] for x in matches),float(f'{avg:.1f}')] for i,(avg,name,matches) in enumerate(ranked[:5])]
    return {'gameweek':gw,'title':'FIXTURE CHECK','kicker':'LOWER OFFICIAL FDR FIRST','lines':[f'{name}: {matches} · FDR {avg:.1f}' for _,name,matches,avg in rows], 'rows':rows,'source':SOURCE_URL}

def _font(size,bold=False):
    paths=(['/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf','/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf'] if bold else ['/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf','/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf'])
    for path in paths:
        if Path(path).is_file(): return ImageFont.truetype(path,size=size)
    return ImageFont.load_default()

def _wrap_pixels(draw,text,font,max_width):
    lines=[]; current=''
    for word in str(text).split():
        candidate=f'{current} {word}'.strip()
        if current and draw.textbbox((0,0),candidate,font=font)[2]>max_width: lines.append(current); current=word
        else: current=candidate
    if current: lines.append(current)
    return lines or ['']

def _fit_card_rows(draw,rows):
    for size in range(34,19,-1):
        fnt=_font(size); wrapped=[_wrap_pixels(draw,row,fnt,1460) for row in rows]; step=size+4
        heights=[max(42,len(row)*step+10) for row in wrapped]
        if sum(heights)+max(0,len(rows)-1)*7<=408 and all(draw.textlength(line,font=fnt)<=1460 for row in wrapped for line in row): return fnt,wrapped,heights,step
    raise RuntimeError('Day 3 graphic copy exceeds the safe card area; refusing a truncated graphic.')

def render_graphic(background_path,destination,slide,*,gameweek,scene_index=SCENE_INDEX):
    """Same 1920×1080 inset geometry, typography, color and scene rail as upstream."""
    with Image.open(background_path) as source: background=source.convert('RGB').resize((WIDTH,HEIGHT),Image.Resampling.LANCZOS)
    canvas=background.convert('RGBA'); overlay=Image.new('RGBA',(WIDTH,HEIGHT),(0,0,0,0)); draw=ImageDraw.Draw(overlay)
    accent=SCENE_ACCENTS[(scene_index-1)%len(SCENE_ACCENTS)]
    draw.rounded_rectangle(CARD_PANEL,radius=30,fill=(8,15,26,247),outline=(*accent,255),width=2)
    draw.rounded_rectangle((105,255,114,895),radius=5,fill=(*accent,255))
    kicker=str(slide.get('kicker') or f'FPL VORTEX · GAMEWEEK {gameweek}').upper(); title=str(slide.get('title') or 'FPL VORTEX')
    for text,y,max_width,font_size,colour in ((kicker,280,1330,25,accent),(title,333,1570,56,(248,250,252))):
        size=font_size
        while size>20 and draw.textlength(text,font=_font(size,bold=True))>max_width: size-=1
        fnt=_font(size,bold=True)
        if draw.textlength(text,font=fnt)>max_width: raise RuntimeError('Day 3 heading exceeds the safe card area')
        draw.text((165,y),text,font=fnt,fill=(*colour,255))
    draw.text((1755,280),f'{scene_index:02d} / 10',anchor='ra',font=_font(24,bold=True),fill=(*accent,255))
    draw.line((165,408,1755,408),fill=(57,71,88,255),width=2)
    rows=[str(line) for line in slide.get('lines') or []]; fnt,wrapped,heights,step=_fit_card_rows(draw,rows); y=426
    for index,(lines,row_height) in enumerate(zip(wrapped,heights)):
        draw.rounded_rectangle((165,y,1755,y+row_height),radius=12,fill=(23,33,47,255) if index%2==0 else (18,27,40,255))
        draw.rounded_rectangle((165,y+7,171,y+row_height-7),radius=3,fill=(*accent,255))
        for offset,line in enumerate(lines): draw.text((193,y+5+offset*step),line,font=fnt,fill=(238,244,250,255))
        y+=row_height+7
    draw.rounded_rectangle(PROGRESS_BOX,radius=4,fill=(48,60,73,255)); canvas=Image.alpha_composite(canvas,overlay).convert('RGB')
    destination=Path(destination); destination.parent.mkdir(parents=True,exist_ok=True); pending=destination.with_name(destination.stem+'.pending.png')
    try: canvas.save(pending,format='PNG',optimize=True); pending.replace(destination)
    finally: pending.unlink(missing_ok=True)

def valid_template(path):
    raw=Path(path).read_bytes(); sha=hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()
    if sha!=TEMPLATE_BLOB: raise ValueError('Day 3 original template B blob checksum mismatch')
    with Image.open(path) as image:
        w,h=image.size
        if w<1280 or h<720 or abs(w/h-16/9)>.003: raise ValueError('Day 3 template geometry mismatch')
        image.verify()

def get_template(cache):
    cache=Path(cache); cache.mkdir(parents=True,exist_ok=True); target=cache/'day3-template-b-original.png'
    if target.exists():
        try: valid_template(target); return target
        except (OSError,ValueError): target.unlink(missing_ok=True)
    response=requests.get(TEMPLATE_URL,headers={'User-Agent':'FPL-VORTEX-Excel/8.0'},timeout=(8,30)); response.raise_for_status()
    pending=target.with_suffix('.pending')
    try:
        pending.write_bytes(response.content); valid_template(pending); pending.replace(target); return target
    finally: pending.unlink(missing_ok=True)

def render_publishable(path,slide,cache):
    if not slide.get('rows'): raise ValueError('No verified upcoming official FDR rows')
    raw=get_template(cache)
    # Upstream prepare_assets first normalizes to 3840×2160, then the card renderer to 1920×1080.
    normalized=Path(cache)/'day3-template-b-normalized.png'
    with Image.open(raw) as image: image.convert('RGB').resize((3840,2160),Image.Resampling.LANCZOS).save(normalized,format='PNG',optimize=True)
    render_graphic(normalized,path,slide,gameweek=slide['gameweek'])

def preview(path,slide,assets):
    """Preview only: actual brand assets, explicit replacement-background warning."""
    assets=Path(assets); path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    background=Image.new('RGB',(WIDTH,HEIGHT),'#0b1425'); draw=ImageDraw.Draw(background)
    draw.rounded_rectangle((18,18,1902,1062),radius=26,outline='#99d7c5',width=3)
    with Image.open(assets/'logo.png') as im:
        logo=im.convert('RGB'); logo.thumbnail((460,140)); background.paste(logo,(70,48))
    draw.text((1850,72),f"GW{slide['gameweek']} | FPL VORTEX",anchor='ra',font=_font(32,True),fill='#99d7c5')
    draw.text((1850,120),'LAYOUT PREVIEW — ORIGINAL DAY 3 BACKGROUND UNAVAILABLE',anchor='ra',font=_font(19,True),fill='#f0c584')
    with Image.open(assets/'footer.png') as im:
        foot=im.convert('RGB'); foot.thumbnail((900,95)); background.paste(foot,(WIDTH//2-foot.width//2,955))
    tmp=path.with_name('day3-preview-background.png'); background.save(tmp)
    try: render_graphic(tmp,path,slide,gameweek=slide['gameweek'])
    finally: tmp.unlink(missing_ok=True)
