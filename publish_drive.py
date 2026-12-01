"""Optional Drive delivery; independent of computation. Never overwrites unrelated files."""
import hashlib,json,os,sys
from pathlib import Path
from dashboard import SHEETS,slug

MARKER={'fplVortexManaged':'v7'}

def digest(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'md5').hexdigest()

def planned_files(root):
    yield 'workbook',root/'FPL-Vortex.xlsx','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    for name in SHEETS:
        key=slug(name)
        for suffix,mime in [('.png','image/png'),('_caption.txt','text/plain'),('_hashtags.txt','text/plain'),('_post.txt','text/plain')]:
            yield 'graphics',root/'Graphics'/(key+suffix),mime

def sync(service,root,folder_id,graphics_id,media_factory):
    files=service.files(); folders={'workbook':folder_id,'graphics':graphics_id}
    for kind,fid in folders.items():
        m=files.get(fileId=fid,fields='id,mimeType,trashed,parents').execute()
        if m.get('trashed') or m.get('mimeType')!='application/vnd.google-apps.folder': raise ValueError('Invalid configured Drive folder')
        if kind=='graphics' and folder_id not in m.get('parents',[]): raise ValueError('Graphics is not inside configured output folder')
    results={'uploaded':0,'updated':0,'unchanged':0,'withheld':0}; previous={}
    for kind,path,mime in planned_files(root):
        folder=folders[kind]; q=f"'{folder}' in parents and trashed = false and name = '{path.name}'"
        records=files.list(q=q,fields='nextPageToken,files(id,name,mimeType,md5Checksum,appProperties,modifiedTime)',pageSize=100).execute()
        existing=records.get('files',[])
        if len(existing)>1 or records.get('nextPageToken'): raise ValueError(f'Ambiguous Drive filename: {path.name}')
        old=existing[0] if existing else None
        if old: previous[path.name]=old
        if not path.is_file():
            if path.name not in ('price_watch.png','fixture_difficulty.png'): raise FileNotFoundError(path)
            # Only trash a stale PNG previously created/managed by this automation.
            if old and old.get('appProperties',{}).get('fplVortexManaged')=='v7': files.update(fileId=old['id'],body={'trashed':True}).execute()
            elif old: raise ValueError('Unmanaged withheld PNG remains; remove it manually to avoid stale posting')
            results['withheld']+=1; continue
        if old and old['mimeType']!=mime: raise ValueError(f'Unexpected MIME type: {path.name}')
        if old and old.get('md5Checksum')==digest(path) and os.getenv('VORTEX_STRICT')!='1': results['unchanged']+=1;continue
        if old and old.get('appProperties',{}).get('fplVortexManaged')!='v7': raise ValueError(f'Existing unmanaged file: {path.name}; review before replacing')
        media=media_factory(str(path),mimetype=mime,resumable=False)
        if old: files.update(fileId=old['id'],media_body=media,fields='id').execute();results['updated']+=1
        else: files.create(body={'name':path.name,'parents':[folder],'appProperties':MARKER},media_body=media,fields='id').execute();results['uploaded']+=1
    if os.getenv('VORTEX_STRICT')=='1':
        if results['withheld'] or results['uploaded']+results['updated']!=53: raise ValueError('Incomplete strict Drive delivery')
        verified=[]
        for kind,path,mime in planned_files(root):
            q=f"'{folders[kind]}' in parents and trashed = false and name = '{path.name}'"
            records=files.list(q=q,fields='nextPageToken,files(id,name,md5Checksum,modifiedTime,mimeType)',pageSize=100).execute()
            rows=records.get('files',[])
            if len(rows)!=1 or records.get('nextPageToken') or rows[0].get('md5Checksum')!=digest(path) or rows[0].get('mimeType')!=mime: raise ValueError('Drive readback mismatch: '+path.name)
            from datetime import datetime, timezone, timedelta
            stamp=datetime.fromisoformat(rows[0]['modifiedTime'].replace('Z','+00:00'))
            if not timedelta(0)<=datetime.now(timezone.utc)-stamp<=timedelta(minutes=45): raise ValueError('Drive file stale: '+path.name)
            if path.name in previous and (rows[0]['id']!=previous[path.name]['id'] or rows[0]['modifiedTime']<=previous[path.name]['modifiedTime']): raise ValueError('Drive overwrite did not preserve ID and advance timestamp: '+path.name)
            verified.append(rows[0]); print('VERIFIED DRIVE '+json.dumps(rows[0],sort_keys=True))
        folder_files=files.list(q=f"'{graphics_id}' in parents and trashed = false",fields='nextPageToken,files(id,name)',pageSize=1000).execute()
        expected={p.name for kind,p,mime in planned_files(root) if kind=='graphics'}
        actual=[r['name'] for r in folder_files.get('files',[]) if r['name'].lower().endswith(('.png','.txt'))]
        if folder_files.get('nextPageToken') or len(actual)!=52 or set(actual)!=expected: raise ValueError('Drive graphics folder does not have exactly the 13 PNG / 39 TXT managed files')
        (root/'drive_receipt.json').write_text(json.dumps(verified,indent=2))
    return results

def main():
    from google_credentials import google_credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    creds=google_credentials()
    service=build('drive','v3',credentials=creds,cache_discovery=False)
    print(sync(service,Path(sys.argv[1]),os.environ['GOOGLE_DRIVE_FOLDER_ID'],os.environ['GOOGLE_DRIVE_GRAPHICS_ID'],MediaFileUpload))
if __name__=='__main__':main()
