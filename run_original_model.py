"""Execute only the user's canonical Day 1 data/model blocks (0 through Phase 12).
No video, YouTube, X posting, or writeback to the original model's Drive.
"""
import hashlib,json,os,re,shutil,subprocess,sys
from datetime import datetime,timezone,timedelta
from pathlib import Path
SOURCE_COMMIT='ecb350834cabb593ef134288659590aec6837160'
SOURCE_BLOB='c9071482f7e87865dd7b61512b34fcdf3b8f891d'
LABELS=['0','1','2','3','5','6','7','7A','8','9','12','13','13A','13B','13C','13D','13E','13F']

def model_blocks(source):
    marker=re.compile(r'(?m)(?=^# ={20,}\n# [^\n]*\bCELL\s+\d+[A-Za-z]?\b[^\n]*\n)')
    cells=[part for part in marker.split(source) if part.strip()]
    if len(cells)!=33: raise ValueError('Unexpected canonical Day 1 cell count')
    selected=[]
    for cell in cells[1:19]:
        match=re.search(r'(?m)^# [^\n]*\bCELL\s+(\d+[A-Za-z]?)\b',cell)
        if not match: raise ValueError('Missing canonical block label')
        selected.append((match.group(1),cell))
    if [label for label,_ in selected]!=LABELS: raise ValueError('Unexpected canonical Day 1 model block order')
    return selected

def main(source_repo,out, *, handoff_out=None):
    source_repo=source_repo.resolve();out=out.resolve()
    source=source_repo/'1_final_day1.py'
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=source_repo,text=True).strip()
    blob=subprocess.check_output(['git','hash-object',str(source)],cwd=source_repo,text=True).strip()
    if (commit,blob)!=(SOURCE_COMMIT,SOURCE_BLOB): raise ValueError('Canonical producer commit/blob differs from reviewed source')
    started=datetime.now(timezone.utc)
    sys.path.insert(0,str(source_repo))
    os.chdir(source_repo)
    from vortex.day1_notebook_runtime import patch_day1_fpl_session
    from vortex.day1_preflight import fetch_json,select_review,verify_notebook_snapshot
    review,preview,deadline,status=select_review(fetch_json('/bootstrap-static/'),fetch_json('/fixtures/'))
    os.environ.update(VORTEX_DAY1_REVIEW_GW=str(review),VORTEX_DAY1_PREVIEW_GW=str(preview),VORTEX_DAY1_PREVIEW_DEADLINE=deadline.isoformat())
    from IPython.core.interactiveshell import InteractiveShell
    shell=InteractiveShell.instance();shell.autoawait=True;shell.user_ns['__name__']='__main__'
    blocks=model_blocks(patch_day1_fpl_session(source.read_text(encoding='utf-8')))
    for label,cell in blocks:
        print('::group::Canonical Vortex model block '+label,flush=True)
        try:
            result=shell.run_cell(cell,store_history=False,silent=False)
            if result.error_before_exec or result.error_in_exec or not result.success:
                raise RuntimeError('Original Vortex model block failed: '+label) from (result.error_before_exec or result.error_in_exec)
            if label=='3': verify_notebook_snapshot(shell.user_ns)
        finally: print('::endgroup::',flush=True)
    ns=shell.user_ns
    if not ns.get('PHASE12_READY') or not ns.get('PHASE12_SNAPSHOT_CREATED') or not ns.get('PHASE10_READY'):
        raise RuntimeError('Original model did not create a fresh Phase 12 forecast')
    package=Path(ns['PHASE12_SNAPSHOT_PATH']).resolve()
    snapshot_root=Path('/content/drive/MyDrive/FPL_VORTEX_DATA/06_SNAPSHOTS').resolve()
    if not package.is_relative_to(snapshot_root): raise ValueError('Unexpected Phase 12 package location')
    manifest=json.loads((package/'manifest.json').read_text())
    stamp=datetime.fromisoformat(manifest['forecast_timestamp'].replace('Z','+00:00'))
    if not started<=stamp<=datetime.now(timezone.utc) or int(manifest['gameweek'])!=int(preview) or not manifest.get('is_pre_deadline'):
        raise ValueError('Producer returned a stale/mismatched forecast')
    if not manifest.get('immutable_forecast_package') or not manifest.get('phase_versions',{}).get('phase10'):
        raise ValueError('Missing original model provenance')
    out.mkdir(parents=True,exist_ok=True)
    for name in ('manifest.json','player_gameweek_forecast.json','team_fdr.json'):
        shutil.copy2(package/name,out/name)
    receipt={'source_repo':'mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST','commit':commit,'source_blob':blob,'snapshot_id':manifest['snapshot_id'],'forecast_timestamp':manifest['forecast_timestamp'],'production_flags':manifest['production_flags'],'sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file()}}
    (out/'producer_receipt.json').write_text(json.dumps(receipt,indent=2))
    print('CANONICAL MODEL RECEIPT '+json.dumps(receipt,sort_keys=True))
    if handoff_out is not None:
        from forecast_handoff import export_handoff
        from forecast_handoff import instant
        official_bootstrap=fetch_json('/bootstrap-static/')
        official_fixtures=fetch_json('/fixtures/')
        _, checked_preview, checked_deadline, _=select_review(official_bootstrap,official_fixtures)
        if checked_preview != preview or checked_deadline != deadline:
            raise RuntimeError('Official preview target changed during model calculation')
        first_deadline=instant(min(official_bootstrap['events'],key=lambda e:e['id'])['deadline_time'])
        year=first_deadline.year
        result=export_handoff(package,handoff_out,season=f'{year}-{(year+1)%100:02}',
                              gameweek=preview,deadline=deadline)
        print('PRIVATE HANDOFF STATUS '+result['status'])
        if result['reasons']:
            raise RuntimeError('Original Phase 12 handoff blocked: '+', '.join(result['reasons']))
if __name__=='__main__':
    import argparse
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source_repo',type=Path)
    cli.add_argument('output',type=Path)
    cli.add_argument('--private-handoff',type=Path)
    args=cli.parse_args()
    main(args.source_repo,args.output,handoff_out=args.private_handoff.resolve() if args.private_handoff else None)
