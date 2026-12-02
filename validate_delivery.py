"""Fail-closed gate for live Vortex data. Never treats archived output as current."""
import json, sys, math, zipfile
from datetime import datetime, timezone, timedelta
from pathlib import Path
from collections import Counter
from openpyxl import load_workbook
from PIL import Image
from dashboard import WORKBOOK_SHEETS, SHEETS, slug

def require(ok, msg):
    if not ok: raise ValueError(msg)

def fresh(value, now):
    try:
        at=datetime.fromisoformat(value.replace('Z','+00:00'))
        return timedelta(0)<=now-at<=timedelta(minutes=45)
    except (ValueError,TypeError,AttributeError,OverflowError): return False

def validate(root, now=None, *, graphics_only=False):
    now=now or datetime.now(timezone.utc)
    p=json.loads((root/'analytics.json').read_text())
    errors=[]
    def check(ok,msg):
        if not ok: errors.append(msg)
    for k in ('retrieved_at','model_forecast_at','elite_collected_at'):
        check(fresh(p.get(k),now),f'{k} missing/stale (>45 minutes)')
    check(p.get('model_gameweek')==p.get('gameweek') and p.get('gameweek') is not None,'Model gameweek mismatch')
    provenance=p.get('model_provenance') or {}
    check(provenance.get('source_blob')=='c9071482f7e87865dd7b61512b34fcdf3b8f891d' and provenance.get('forecast_timestamp')==p.get('model_forecast_at') and provenance.get('snapshot_id')==p.get('model_snapshot_id'),'Missing canonical live producer provenance')
    reports=p.get('sheets',{})
    check(set(reports)==set(WORKBOOK_SHEETS),'Required workbook sheet set mismatch')
    for name in WORKBOOK_SHEETS:
        report=reports.get(name,{})
        rows=report.get('rows',[])
        check(bool(rows),f'{name}: missing/empty')
        print(f'{name}: {len(rows)} rows')
        if name in ('Transfer Picks','Player xPts','Expected Minutes','Haul Potential','Model Confidence','xPts Value'):
            check(len(rows)==12,f'{name}: expected 12 verified rows')
            for row in rows:
                check(len(row)>=10 and all(isinstance(x,(int,float)) and math.isfinite(x) for x in row[4:10]),f'{name}: partial/non-numeric forecast row')
        if name in ('Team Form - Last 5','Fixture Difficulty'):
            check(len(rows)==20,f'{name}: expected all 20 clubs')
        if name=='Transfer Picks':
            check(Counter(r[3] for r in rows if len(r)>6)==Counter({'GK':3,'DEF':3,'MID':3,'FWD':3}),'Transfer Picks must contain three per position')
            check(all(len(r)>6 and isinstance(r[6],(int,float)) and r[6]>=60 for r in rows),'Transfer Picks has missing/below 60 xMin')
    db=reports.get('Player Data',{}).get('rows',[])
    check(len(db)>=100,'Player database incomplete')
    identities={(r[1],r[2],r[3]):r for r in db if len(r)>10}
    for name in ('Transfer Picks','Player xPts','Expected Minutes','Haul Potential','Model Confidence','xPts Value'):
        for row in reports.get(name,{}).get('rows',[]):
            player=identities.get(tuple(row[1:4]),[])
            check(len(player)>10 and player[10]=='Vortex',f'{name}: forecast not verified Vortex model')
            if len(player)>10:
                check(row[4:10]==player[4:10],f'{name}: forecast differs from verified database row')
    graphics=root/'Graphics'
    expected={slug(name)+suffix for name in SHEETS for suffix in ('.png','_caption.txt','_hashtags.txt','_post.txt')}
    actual={f.name for f in graphics.iterdir() if f.is_file() and f.suffix.lower() in ('.png','.txt')} if graphics.is_dir() else set()
    check(actual==expected,f'Graphics mismatch: missing {sorted(expected-actual)}; extra {sorted(actual-expected)}')
    for f in sorted(expected & actual):
        path=graphics/f
        check(path.stat().st_size>0,f'Empty file {f}')
        if f.endswith('.png'):
            try:
                with Image.open(path) as im:
                    check(im.format=='PNG',f'{f}: not actually a PNG')
                    im.verify()
            except (OSError,ValueError,SyntaxError): errors.append(f'Invalid PNG {f}')
        elif f.endswith('_caption.txt') or f.endswith('_post.txt'):
            check('DO NOT POST' not in path.read_text().upper(),f'Withheld post {f}')
    if graphics_only:
        for name in SHEETS:
            key=slug(name)
            paths=[graphics/(key+suffix) for suffix in ('_caption.txt','_hashtags.txt','_post.txt')]
            if all(path.is_file() for path in paths):
                body,tags,post=(path.read_text(encoding='utf-8') for path in paths)
                check(post == body+'\n'+tags and post.isascii() and 277<=len(post)<=280,
                      f'{key}: caption plus hashtags must total 277–280 X characters')
                check(len(tags.split())==3 and all(tag.startswith('#') and tag[1:].isalnum() for tag in tags.split()),
                      f'{key}: expected three valid hashtags')
    else:
        try:
            wb=load_workbook(root/'FPL-Vortex.xlsx',read_only=True,data_only=True)
            try:
                check(set(wb.sheetnames)==set(WORKBOOK_SHEETS),'Workbook tab set mismatch')
                for name in WORKBOOK_SHEETS:
                    if name not in wb.sheetnames or name not in reports: continue
                    sheet=wb[name]; report=reports[name]; header=12 if name=='Fixture Difficulty' else 4
                    width=len(report['headers'])
                    check(sheet.cell(2,1).value==report['subtitle'],f'{name}: workbook timestamp differs from analytics')
                    actual_header=[c.value for c in next(sheet.iter_rows(min_row=header,max_row=header,max_col=width))]
                    check(actual_header==report['headers'],f'{name}: workbook header mismatch')
                    actual=sheet.iter_rows(min_row=header+1,max_row=header+len(report['rows']),max_col=width,values_only=True)
                    for number,(expected,row) in enumerate(zip(report['rows'],actual),1):
                        check(list(row)==expected,f'{name}: workbook row {number} differs from analytics')
                    check(sheet.max_row>=header+len(report['rows']),f'{name}: workbook missing data rows')
            finally: wb.close()
        except (OSError,ValueError,zipfile.BadZipFile,KeyError) as exc: errors.append(f'Workbook invalid: {exc}')
    if errors: raise ValueError('\n'.join(errors))
    print('VALIDATED 13 PNGs, 39 TXT files and fresh model/official/elite timestamps' if graphics_only else 'VALIDATED 14 workbook tabs, 13 PNGs, 39 TXT files and fresh model/official/elite timestamps')
if __name__=='__main__':
    validate(Path(sys.argv[1]), graphics_only='--graphics-only' in sys.argv[2:])
