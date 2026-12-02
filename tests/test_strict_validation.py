import unittest
from datetime import datetime,timezone,timedelta
from validate_delivery import fresh,validate
from run_original_model import model_blocks,LABELS
from pathlib import Path
class StrictValidationTest(unittest.TestCase):
    def test_timestamps(self):
        now=datetime.now(timezone.utc)
        self.assertTrue(fresh(now.isoformat(),now))
        self.assertTrue(fresh((now-timedelta(minutes=45)).isoformat(),now))
        for stamp in (None,'bad',(now-timedelta(minutes=46)).isoformat(),(now+timedelta(seconds=1)).isoformat()):
            self.assertFalse(fresh(stamp,now))
    def test_old_output_fails(self):
        p=Path('output')
        if (p/'analytics.json').exists():
            import json
            payload=json.loads((p/'analytics.json').read_text())
            if 'model_provenance' not in payload:
                with self.assertRaises(ValueError): validate(p)
    def test_model_block_contract(self):
        source='metadata\n'+''.join('# ====================\n# CELL '+n+' — test\nprint(1)\n' for n in LABELS+[str(i) for i in range(14,28)])
        self.assertEqual([n for n,c in model_blocks(source)],LABELS)
        with self.assertRaises(ValueError):model_blocks(source.replace('# CELL 13F','# CELL 13Z'))

class FullGateTest(unittest.TestCase):
    """Synthetic isolated unit-test inputs only; never published or used by the model."""
    def setUp(self):
        import tempfile,json
        from PIL import Image
        from dashboard import WORKBOOK_SHEETS,SHEETS,slug,panel,PLAYER_HEADERS,DB_HEADERS,write_workbook
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.now=datetime.now(timezone.utc); stamp=self.now.isoformat()
        self.sheets={}
        ranked=[]; database=[]
        for i in range(1,101):
            pos=('GK','DEF','MID','FWD')[(i-1)//3%4]
            values=[5.0,4.5,75,8.0,70.0,0.9]
            database.append([i,f'TEST {i}','TEST CLUB',pos,*values,'Vortex',1,2,3,4,5,0,0,0])
            if i<=12: ranked.append([i,f'TEST {i}','TEST CLUB',pos,*values])
        forecast_names={'Transfer Picks','Player xPts','Expected Minutes','Haul Potential','Model Confidence','xPts Value'}
        for name in WORKBOOK_SHEETS:
            if name=='Player Data': self.sheets[name]=panel(name,stamp,DB_HEADERS,database,'database')
            elif name in forecast_names: self.sheets[name]=panel(name,stamp,PLAYER_HEADERS,ranked)
            else: self.sheets[name]=panel(name,stamp,['Rank','Club','Metric'],[[i,'TEST CLUB',1] for i in range(1,21 if name in ('Fixture Difficulty','Team Form - Last 5') else 2)])
        self.payload={'gameweek':13,'model_gameweek':13,'model_snapshot_id':'unit-test-only','retrieved_at':stamp,'model_forecast_at':stamp,'elite_collected_at':stamp,'model_provenance':{'source_blob':'c9071482f7e87865dd7b61512b34fcdf3b8f891d','forecast_timestamp':stamp,'snapshot_id':'unit-test-only'},'sheets':self.sheets}
        self.save_payload()
        write_workbook(self.root/'FPL-Vortex.xlsx',self.sheets)
        g=self.root/'Graphics';g.mkdir()
        for name in SHEETS:
            key=slug(name); Image.new('RGB',(8,8)).save(g/(key+'.png'))
            for suffix in ('_caption.txt','_hashtags.txt','_post.txt'): (g/(key+suffix)).write_text('TEST ONLY')
    def save_payload(self):
        import json
        (self.root/'analytics.json').write_text(json.dumps(self.payload))
    def test_complete_gate_passes(self):
        validate(self.root,self.now)
    def test_graphics_only_gate_without_workbook(self):
        from captions import write_caption
        from dashboard import SHEETS,slug
        (self.root/'FPL-Vortex.xlsx').unlink()
        for name in SHEETS:
            write_caption(self.root/'Graphics',slug(name),name,13,{})
        validate(self.root,self.now,graphics_only=True)
        path=self.root/'Graphics'/'player_xpts_post.txt'
        path.write_text('Too short #FPL')
        with self.assertRaisesRegex(ValueError,'277–280'):
            validate(self.root,self.now,graphics_only=True)

    def test_required_empty_sheet_fails(self):
        self.sheets['Expected Minutes']['rows']=[];self.save_payload()
        with self.assertRaisesRegex(ValueError,'Expected Minutes: missing/empty'): validate(self.root,self.now)
    def test_required_missing_sheet_fails(self):
        del self.sheets['Model Confidence'];self.save_payload()
        with self.assertRaisesRegex(ValueError,'Required workbook sheet set mismatch'): validate(self.root,self.now)
    def test_partial_transfer_pick_fails(self):
        self.sheets['Transfer Picks']['rows'][0][6]=None;self.save_payload()
        with self.assertRaisesRegex(ValueError,'partial/non-numeric forecast row'): validate(self.root,self.now)
    def test_stale_timestamp_fails(self):
        self.payload['retrieved_at']=(self.now-timedelta(minutes=46)).isoformat();self.save_payload()
        with self.assertRaisesRegex(ValueError,'retrieved_at missing/stale'): validate(self.root,self.now)
    def test_missing_png_fails(self):
        (self.root/'Graphics'/'player_xpts.png').unlink()
        with self.assertRaisesRegex(ValueError,'Graphics mismatch'):validate(self.root,self.now)
    def test_missing_text_fails(self):
        (self.root/'Graphics'/'player_xpts_caption.txt').unlink()
        with self.assertRaisesRegex(ValueError,'Graphics mismatch'):validate(self.root,self.now)
    def test_empty_text_fails(self):
        (self.root/'Graphics'/'player_xpts_hashtags.txt').write_text('')
        with self.assertRaisesRegex(ValueError,'Empty file'):validate(self.root,self.now)
    def test_workbook_empty_tab_fails(self):
        from openpyxl import load_workbook
        path=self.root/'FPL-Vortex.xlsx'; w=load_workbook(path)
        w['Expected Minutes'].delete_rows(5,12);w.save(path);w.close()
        with self.assertRaisesRegex(ValueError,'Expected Minutes: workbook row'):validate(self.root,self.now)
    def test_missing_google_receipt_fails(self):
        from finalize_delivery import final_receipt
        with self.assertRaises(FileNotFoundError):
            final_receipt(self.root,self.root/'previous.json',{})

    def mock_receipts(self):
        import hashlib,json
        from publish_drive import planned_files
        stamp=self.now.isoformat()
        sheet={'spreadsheet_id':'TEST-SHEET','retrieved_at':stamp,'sheets':[{'name':name,'row_count':len(p['rows']),'subtitle':p['subtitle'],'verified_at':stamp} for name,p in self.sheets.items()]}
        drive=[{'name':path.name,'id':f'TEST-FILE-{i}','md5Checksum':hashlib.md5(path.read_bytes()).hexdigest(),'modifiedTime':stamp,'mimeType':mime} for i,(_,path,mime) in enumerate(planned_files(self.root))]
        (self.root/'sheet_receipt.json').write_text(json.dumps(sheet))
        (self.root/'drive_receipt.json').write_text(json.dumps(drive))
        return sheet,drive
    def test_two_consecutive_schedule_receipts(self):
        import json
        from finalize_delivery import final_receipt
        sheet,drive=self.mock_receipts()
        env={'GOOGLE_SHEET_ID':'TEST-SHEET','GITHUB_RUN_ID':'2','GITHUB_RUN_NUMBER':'2','GITHUB_EVENT_NAME':'schedule','GITHUB_REPOSITORY':'test/repo'}
        old=(self.now-timedelta(minutes=30)).isoformat()
        previous={'run_number':1,'event':'schedule','retrieved_at':old,'model_forecast_at':old,'run_url':'https://github.com/test/repo/actions/runs/1','sheet':sheet,'drive':[dict(f,modifiedTime=old) for f in drive]}
        p=self.root/'previous.json';p.write_text(json.dumps(previous))
        receipt=final_receipt(self.root,p,env)
        self.assertTrue(receipt['consecutive_schedule_pair_verified'])
        previous['drive'][0]['id']='DIFFERENT';p.write_text(json.dumps(previous))
        with self.assertRaisesRegex(ValueError,'same Drive IDs'):final_receipt(self.root,p,env)
    def test_sheet_api_failure_not_swallowed(self):
        import os,sys
        from unittest.mock import patch,MagicMock
        import publish_sheet
        svc=MagicMock()
        svc.spreadsheets.return_value.get.return_value.execute.return_value={'properties':{'title':'FPL Vortex — Player Analytics'},'sheets':[{'properties':{'title':name,'sheetId':i,'gridProperties':{'rowCount':1000,'columnCount':30}}} for i,name in enumerate(self.sheets)]}
        svc.spreadsheets.return_value.batchUpdate.return_value.execute.side_effect=RuntimeError('simulated Sheet write failure')
        with patch.dict(os.environ,{'VORTEX_STRICT':'1','GOOGLE_SHEET_ID':'TEST-SHEET'}),patch.object(sys,'argv',['publish_sheet.py',str(self.root/'analytics.json')]),patch('publish_sheet.google_credentials'),patch('publish_sheet.build',return_value=svc):
            with self.assertRaisesRegex(RuntimeError,'simulated Sheet write failure'):publish_sheet.main()
        self.assertFalse((self.root/'sheet_receipt.json').exists())
    def test_drive_api_failure_not_swallowed(self):
        import os
        from unittest.mock import patch,MagicMock
        from publish_drive import sync
        svc=MagicMock()
        svc.files.return_value.get.return_value.execute.return_value={'mimeType':'application/vnd.google-apps.folder','parents':['TEST-ROOT']}
        svc.files.return_value.list.return_value.execute.return_value={'files':[]}
        svc.files.return_value.create.return_value.execute.side_effect=RuntimeError('simulated Drive write failure')
        with patch.dict(os.environ,{'VORTEX_STRICT':'1'}):
            with self.assertRaisesRegex(RuntimeError,'simulated Drive write failure'):sync(svc,self.root,'TEST-ROOT','TEST-GRAPHICS',lambda *a,**k:None)
        self.assertFalse((self.root/'drive_receipt.json').exists())
