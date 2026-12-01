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
    results={'uploaded':0,'updated':0,'unchanged':0,'withheld':0}
    for kind,path,mime in planned_files(root):
        folder=folders[kind]; q=f"'{folder}' in parents and trashed = false and name = '{path.name}'"
        records=files.list(q=q,fields='nextPageToken,files(id,name,mimeType,md5Checksum,appProperties)',pageSize=100).execute()
        existing=records.get('files',[])
        if len(existing)>1 or records.get('nextPageToken'): raise ValueError(f'Ambiguous Drive filename: {path.name}')
        old=existing[0] if existing else None
        if not path.is_file():
            if path.name not in ('price_watch.png','fixture_difficulty.png'): raise FileNotFoundError(path)
            # Only trash a stale PNG previously created/managed by this automation.
            if old and old.get('appProperties',{}).get('fplVortexManaged')=='v7': files.update(fileId=old['id'],body={'trashed':True}).execute()
            elif old: raise ValueError('Unmanaged withheld PNG remains; remove it manually to avoid stale posting')
            results['withheld']+=1; continue
        if old and old['mimeType']!=mime: raise ValueError(f'Unexpected MIME type: {path.name}')
        if old and old.get('md5Checksum')==digest(path): results['unchanged']+=1;continue
        if old and old.get('appProperties',{}).get('fplVortexManaged')!='v7': raise ValueError(f'Existing unmanaged file: {path.name}; review before replacing')
        media=media_factory(str(path),mimetype=mime,resumable=False)
        if old: files.update(fileId=old['id'],media_body=media,fields='id').execute();results['updated']+=1
        else: files.create(body={'name':path.name,'parents':[folder],'appProperties':MARKER},media_body=media,fields='id').execute();results['uploaded']+=1
    return results

def main():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    info=json.loads(os.environ['GOOGLE_DRIVE_OAUTH_JSON']);creds=Credentials.from_authorized_user_info(info,scopes=['https://www.googleapis.com/auth/drive'])
    service=build('drive','v3',credentials=creds,cache_discovery=False)
    print(sync(service,Path(sys.argv[1]),os.environ['GOOGLE_DRIVE_FOLDER_ID'],os.environ['GOOGLE_DRIVE_GRAPHICS_ID'],MediaFileUpload))
if __name__=='__main__':main()
