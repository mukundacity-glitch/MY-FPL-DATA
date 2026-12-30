"""Use existing authorized-user Google OAuth grants; never print/store secrets in reports."""
import json, os
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
DRIVE='https://www.googleapis.com/auth/drive'
SHEETS='https://www.googleapis.com/auth/spreadsheets'

def google_credentials(kind='drive'):
    if kind=='sheets' and os.getenv('GOOGLE_SHEETS_OAUTH_JSON'):
        info=json.loads(os.environ['GOOGLE_SHEETS_OAUTH_JSON']); scope=SHEETS
    elif os.getenv('GOOGLE_DRIVE_OAUTH_JSON'):
        info=json.loads(os.environ['GOOGLE_DRIVE_OAUTH_JSON']); scope=DRIVE
    else:
        info={k:os.getenv(v) for k,v in [('client_id','GOOGLE_OAUTH_CLIENT_ID'),('client_secret','GOOGLE_OAUTH_CLIENT_SECRET'),('refresh_token','GOOGLE_OAUTH_REFRESH_TOKEN')]}
        scope=DRIVE
    if not all(info.get(k) for k in ('client_id','client_secret','refresh_token')):
        raise RuntimeError('Missing Google OAuth authorization: set GOOGLE_DRIVE_OAUTH_JSON or the three existing Day 1 GOOGLE_OAUTH_* secrets in MY-FPL-DATA.')
    info['token_uri']='https://oauth2.googleapis.com/token'
    creds=Credentials.from_authorized_user_info(info,scopes=[scope])
    creds.refresh(Request())
    return creds

def preflight():
    from googleapiclient.discovery import build
    drive=build('drive','v3',credentials=google_credentials(),cache_discovery=False)
    files=drive.files()
    root=os.environ['GOOGLE_DRIVE_FOLDER_ID']; graphics=os.environ['GOOGLE_DRIVE_GRAPHICS_ID']
    for folder in (root,graphics):
        m=files.get(fileId=folder,fields='id,name,mimeType,trashed,parents,capabilities(canAddChildren)').execute()
        if m.get('trashed') or m.get('mimeType')!='application/vnd.google-apps.folder' or not m.get('capabilities',{}).get('canAddChildren') or (folder==graphics and root not in m.get('parents',[])):
            raise RuntimeError('Configured Drive folder inaccessible or not writable')
    service=build('sheets','v4',credentials=google_credentials('sheets'),cache_discovery=False)
    sheet=service.spreadsheets().get(spreadsheetId=os.environ['GOOGLE_SHEET_ID'],fields='properties(title)').execute()
    if sheet['properties']['title']!='FPL Vortex — Player Analytics': raise ValueError('Unexpected Google Sheet title')
    m=files.get(fileId=os.environ['GOOGLE_SHEET_ID'],fields='capabilities(canEdit)').execute()
    if not m.get('capabilities',{}).get('canEdit'): raise ValueError('Google Sheet is not editable by OAuth user')
    print('Google Drive destination folders and existing Google Sheet authorization verified.')
if __name__=='__main__': preflight()
