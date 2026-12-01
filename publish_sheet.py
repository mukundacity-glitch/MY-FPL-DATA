"""Optional publication to a dedicated, existing native spreadsheet. Never used as input."""
import json,os,sys
from pathlib import Path
from datetime import datetime, timezone
from google_credentials import google_credentials
from googleapiclient.discovery import build
from dashboard import SHEETS, WORKBOOK_SHEETS

def rgb(h):return dict(zip(('red','green','blue'),[int(h[i:i+2],16)/255 for i in (0,2,4)]))
def cell(v,fill,fg='FFFFFF',size=11,bold=False):
    val={} if v is None else {'userEnteredValue':{'numberValue':v} if isinstance(v,(float,int)) else {'stringValue':str(v)}}
    val['userEnteredFormat']={'backgroundColor':rgb(fill),'textFormat':{'foregroundColor':rgb(fg),'fontFamily':'Arial','fontSize':size,'bold':bold},'verticalAlignment':'MIDDLE','wrapStrategy':'CLIP'};return val

def requests_for_sheet(old,p):
    sid=old['sheetId']; grid=old['gridProperties']; n=len(p['headers']); db=p['kind']=='database'; height=max(10,len(p['rows'])+6); width=max(3,n)
    day3=p.get('title')=='FIXTURE DIFFICULTY'
    rows=[[p['title']],[p['subtitle']],[]]
    if day3:
        check=p.get('day3_fixture') or {}; lines=check.get('lines',[])[:5]
        if not lines: lines=['No verified official difficulty for the Day 3 graphic']
        rows += [['DAY 3 · FIXTURE CHECK | LOWER OFFICIAL FDR FIRST'],['Upcoming GW'+str(check.get('gameweek','—'))+' · Official FPL API · '+p.get('day3_stamp','')],*[[line] for line in lines],*[[] for _ in range(5-len(lines))],['FIVE-GAMEWEEK PLANNING MATRIX · separate rating source as labeled above']]
    header=len(rows); rows += [p['headers'],*p['rows']]
    if not p['rows']: rows.append(['NO VERIFIED DATA — DO NOT POST'])
    if not db: rows.append(['FPL VORTEX · Follow for daily updates · Forecasts are estimates'])
    height=max(10,len(rows))
    def fmt(r,i):
        if day3 and 3<=i<=10:
            return {'values':[cell(r[j] if j<len(r) else None,'081526' if i in (3,10) else '142438' if i==4 else '17212F' if i%2 else '121B28','99D7C5' if i in (3,10) else 'F8FAFC',15 if i in (3,10) else 12,i in (3,10)) for j in range(width)]}
        return {'values':[cell(r[j] if j<len(r) else None,'130D30' if i in (0,len(rows)-1) and not db else '5425A8' if i==header else '241947' if i<3 else '191534' if i%2==0 else '231C45','B6FF65' if (i>header and j==p.get('metric')) else 'FFFFFF',20 if i==0 else 11,i in (0,header) or (i>header and j==p.get('metric'))) for j in range(width)]}
    out=[{'unmergeCells':{'range':{'sheetId':sid,'startRowIndex':0,'endRowIndex':grid['rowCount'],'startColumnIndex':0,'endColumnIndex':grid['columnCount']}}},{'clearBasicFilter':{'sheetId':sid}},{'updateSheetProperties':{'properties':{'sheetId':sid,'gridProperties':{'rowCount':height,'columnCount':width,'hideGridlines':True,'frozenRowCount':4 if db else 0,'frozenColumnCount':0}},'fields':'gridProperties'}},{'updateCells':{'range':{'sheetId':sid,'startRowIndex':0,'endRowIndex':height,'startColumnIndex':0,'endColumnIndex':width},'rows':[fmt(r,i) for i,r in enumerate(rows)],'fields':'userEnteredValue,userEnteredFormat'}}]
    for i in [0,1,2]+(list(range(3,11)) if day3 else [])+([] if db else [len(rows)-1]): out.append({'mergeCells':{'range':{'sheetId':sid,'startRowIndex':i,'endRowIndex':i+1,'startColumnIndex':0,'endColumnIndex':width},'mergeType':'MERGE_ALL'}})
    for i,h in enumerate(p['headers']):out.append({'updateDimensionProperties':{'range':{'sheetId':sid,'dimension':'COLUMNS','startIndex':i,'endIndex':i+1},'properties':{'pixelSize':195 if h in ('Player','Club','Section','Insight','Status') else 130 if h.startswith('GW') or h in ('Forecast source','Coverage') else 100},'fields':'pixelSize'}})
    out.append({'updateDimensionProperties':{'range':{'sheetId':sid,'dimension':'ROWS','startIndex':0,'endIndex':height},'properties':{'pixelSize':22 if len(p['rows'])>12 else 29},'fields':'pixelSize'}})
    out.append({'updateDimensionProperties':{'range':{'sheetId':sid,'dimension':'ROWS','startIndex':0,'endIndex':1},'properties':{'pixelSize':44},'fields':'pixelSize'}})
    if db:out.append({'setBasicFilter':{'filter':{'range':{'sheetId':sid,'startRowIndex':3,'endRowIndex':4+len(p['rows']),'startColumnIndex':0,'endColumnIndex':n}}}})
    return out

def main():
    payload=json.load(open(sys.argv[1],encoding='utf-8')); sid=os.environ['GOOGLE_SHEET_ID']; creds=google_credentials('sheets'); svc=build('sheets','v4',credentials=creds,cache_discovery=False).spreadsheets(); meta=svc.get(spreadsheetId=sid,fields='properties(title),sheets(properties)').execute(); tabs={s['properties']['title']:s['properties'] for s in meta['sheets']}
    strict=os.getenv('VORTEX_STRICT')=='1'
    names=WORKBOOK_SHEETS if strict else SHEETS
    if meta['properties']['title']!='FPL Vortex — Player Analytics' or set(payload['sheets'])!=set(names) or set(tabs) not in (set(names),set(SHEETS)):raise ValueError('Refusing to overwrite an unexpected spreadsheet or tab set')
    if strict and 'Model Confidence' not in tabs:
        added=svc.batchUpdate(spreadsheetId=sid,body={'requests':[{'addSheet':{'properties':{'title':'Model Confidence'}}}]}).execute()
        p=added['replies'][0]['addSheet']['properties']; tabs[p['title']]=p
    for name in names:svc.batchUpdate(spreadsheetId=sid,body={'requests':requests_for_sheet(tabs[name],payload['sheets'][name])}).execute()
    if strict:
        verified=[]
        for name in names:
            p=payload['sheets'][name]; first=12 if name=='Fixture Difficulty' else 4
            quoted="'"+name.replace("'","''")+"'"
            result=svc.values().get(spreadsheetId=sid,range=quoted+'!A1:'+chr(64+len(p['headers']))+str(first+len(p['rows'])),valueRenderOption='UNFORMATTED_VALUE').execute().get('values',[])
            if len(result)<first+len(p['rows']) or result[1][0]!=p['subtitle'] or result[first-1]!=p['headers']: raise ValueError('Sheet header/timestamp/row count readback mismatch: '+name)
            for expected,actual in zip(p['rows'],result[first:]):
                expected=[v if v is not None else '' for v in expected]
                actual=actual+['']*(len(expected)-len(actual))
                if expected!=actual: raise ValueError('Sheet data readback mismatch: '+name)
            verified.append({'name':name,'row_count':len(p['rows']),'subtitle':p['subtitle'],'verified_at':datetime.now(timezone.utc).isoformat()})
            print(f'VERIFIED SHEET {name}: {len(p["rows"])} rows | {p["subtitle"]}')
        (Path(sys.argv[1]).parent/'sheet_receipt.json').write_text(json.dumps({'spreadsheet_id':sid,'sheets':verified,'retrieved_at':payload['retrieved_at']},indent=2))
    print('Published to existing dedicated Google Sheet; no new files created.')
if __name__=='__main__':main()
