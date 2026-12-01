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
