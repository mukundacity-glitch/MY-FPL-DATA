"""Restore original model state to ephemeral local disk, never write to source Drive folders."""
import json, os, subprocess, tempfile
from pathlib import Path
from google_credentials import google_credentials
ROOT=Path('/content/drive/MyDrive')
PATHS=('FPL_VORTEX/MODEL_INPUTS','FPL_VORTEX/DECISION_ENGINE','FPL_VORTEX/RAW_DATA','FPL_VORTEX/MODEL_HISTORY','FPL_VORTEX/elements','elements','FPL_VORTEX_DATA/03_ELITE_MANAGERS','FPL_VORTEX_DATA/04_MASTER','FPL_VORTEX_DATA/05_MODEL_HISTORY','FPL_VORTEX_DATA/06_SNAPSHOTS','FPL_VORTEX_DATA/07_LOGS')
def restore():
    if not ROOT.is_dir(): raise RuntimeError('Ephemeral model workspace not prepared')
    creds=google_credentials()
    expiry=creds.expiry.isoformat()
    if not expiry.endswith('Z') and '+' not in expiry: expiry+='Z'
    token={'access_token':creds.token,'token_type':'Bearer','refresh_token':creds.refresh_token,'expiry':expiry}
    with tempfile.TemporaryDirectory() as tmp:
        config=Path(tmp)/'rclone.conf'
        config.write_text('[vortex-drive]\ntype = drive\nclient_id = '+creds.client_id+'\nclient_secret = '+creds.client_secret+'\nscope = drive\ntoken = '+json.dumps(token,separators=(',',':'))+'\n')
        config.chmod(0o600)
        base=['rclone','--config',str(config)]
        # Require access to actual existing governance workspace, not a fabricated empty substitute.
        subprocess.run(base+['lsf','vortex-drive:FPL_VORTEX_DATA','--max-depth','1'],check=True,capture_output=True)
        for remote in PATHS:
            result=subprocess.run(base+['lsf','vortex-drive:'+remote,'--max-depth','1'],capture_output=True,text=True)
            if result.returncode!=0:
                if 'directory not found' in result.stderr.lower() and remote not in ('FPL_VORTEX_DATA/05_MODEL_HISTORY','FPL_VORTEX_DATA/06_SNAPSHOTS'):
                    print('Optional original model state absent: '+remote); continue
                raise RuntimeError('Original model state could not be read: '+remote)
            target=ROOT/remote; target.mkdir(parents=True,exist_ok=True)
            subprocess.run(base+['copy','vortex-drive:'+remote,str(target),'--create-empty-src-dirs','--transfers','4','--checkers','8','--retries','3','--low-level-retries','3'],check=True)
            print('Restored original model input: '+remote)
if __name__=='__main__': restore()
