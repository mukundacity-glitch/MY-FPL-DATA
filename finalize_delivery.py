"""Create a run-specific evidence receipt and prove successive scheduled overwrites."""
import hashlib,json,os,sys
from datetime import datetime,timezone
from pathlib import Path
from validate_delivery import validate,fresh
from dashboard import WORKBOOK_SHEETS
from publish_drive import planned_files

def load(path):
    return json.loads(Path(path).read_text())

def dt(value):
    return datetime.fromisoformat(value.replace('Z','+00:00'))

def final_receipt(root, previous_path, env=None):
    env=os.environ if env is None else env
    root=Path(root); now=datetime.now(timezone.utc)
    validate(root,now)
    p=load(root/'analytics.json')
    sheet=load(root/'sheet_receipt.json')
    drive=load(root/'drive_receipt.json')
    if sheet['spreadsheet_id']!=env['GOOGLE_SHEET_ID'] or sheet['retrieved_at']!=p['retrieved_at']:
        raise ValueError('Google Sheet receipt is not for this run')
    if {s['name'] for s in sheet['sheets']}!=set(WORKBOOK_SHEETS):
        raise ValueError('Missing Google Sheet readback')
    for s in sheet['sheets']:
        report=p['sheets'][s['name']]
        if s['row_count']!=len(report['rows']) or s['subtitle']!=report['subtitle'] or not fresh(s['verified_at'],now):
            raise ValueError('Google Sheet readback differs from this run: '+s['name'])
    if len(drive)!=53 or len({f['id'] for f in drive})!=53 or not all(fresh(f['modifiedTime'],now) for f in drive):
        raise ValueError('Google Drive receipt count, ID, or freshness invalid')
    expected={path.name:path for _,path,_ in planned_files(root)}
    if {f['name'] for f in drive}!=set(expected) or any(f.get('md5Checksum')!=hashlib.md5(expected[f['name']].read_bytes()).hexdigest() for f in drive):
        raise ValueError('Google Drive receipt filenames or checksums differ from the verified local outputs')
    if any(dt(f['modifiedTime']) < dt(p['retrieved_at']) for f in drive):
        raise ValueError('Drive modification precedes this run data timestamp')
    receipt={
        'run_id':int(env['GITHUB_RUN_ID']), 'run_number':int(env['GITHUB_RUN_NUMBER']),
        'run_attempt':int(env.get('GITHUB_RUN_ATTEMPT','1')), 'event':env['GITHUB_EVENT_NAME'],
        'run_url':f"https://github.com/{env['GITHUB_REPOSITORY']}/actions/runs/{env['GITHUB_RUN_ID']}",
        'verified_at':now.isoformat(),'retrieved_at':p['retrieved_at'],'model_forecast_at':p['model_forecast_at'],'elite_collected_at':p['elite_collected_at'],
        'model_snapshot_id':p['model_snapshot_id'],'model_production_flags':p.get('model_production_flags',{}),
        'sheet':sheet,'drive':drive,'consecutive_schedule_pair_verified':False,
    }
    previous_path=Path(previous_path)
    if previous_path.exists():
        prev=load(previous_path)
        if prev['run_number']+1==receipt['run_number'] and prev['event']==receipt['event']=='schedule':
            if not dt(receipt['retrieved_at'])>dt(prev['retrieved_at']) or not dt(receipt['model_forecast_at'])>dt(prev['model_forecast_at']):
                raise ValueError('Consecutive scheduled runs did not advance forecast and data timestamps')
            if receipt['sheet']['spreadsheet_id']!=prev['sheet']['spreadsheet_id']:
                raise ValueError('Consecutive scheduled runs changed destination Google Sheet')
            old={f['name']:f for f in prev['drive']}; new={f['name']:f for f in drive}
            if set(old)!=set(new) or any(new[n]['id']!=old[n]['id'] or dt(new[n]['modifiedTime'])<=dt(old[n]['modifiedTime']) for n in new):
                raise ValueError('Consecutive scheduled runs did not overwrite the same Drive IDs with newer timestamps')
            receipt['consecutive_schedule_pair_verified']=True
            receipt['previous_scheduled_run_url']=prev['run_url']
            print('CONSECUTIVE SCHEDULED DELIVERY VERIFIED: '+prev['run_url']+' -> '+receipt['run_url'])
    (root/'delivery_receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2))
    print('VERIFIED DELIVERY '+json.dumps({'run_url':receipt['run_url'],'data_timestamp':receipt['retrieved_at'],'model_timestamp':receipt['model_forecast_at'],'worksheet_count':len(sheet['sheets']),'drive_count':len(drive),'consecutive_schedule_pair_verified':receipt['consecutive_schedule_pair_verified']},sort_keys=True))
    return receipt
if __name__=='__main__':final_receipt(sys.argv[1],sys.argv[2])
