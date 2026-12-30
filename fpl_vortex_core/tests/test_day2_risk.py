import copy
import hashlib
import json
import math
from pathlib import Path
import unittest
from fpl_vortex_core.adapters import day2_risk as candidate

class Day2RiskParity(unittest.TestCase):
    def setUp(self):
        p=Path(__file__).resolve().parents[2]/'legacy_benchmarks/v1/notebooks/DAY2_source.ipynb'
        self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),candidate.SOURCE_SHA256)
        self.source=''.join(json.loads(p.read_bytes())['cells'][4]['source']).splitlines()
        self.env={'_s5_math':math,'_s6_math':math}
    def runlines(self,start,end):
        exec('\n'.join(self.source[start-1:end]),self.env)
    def rows(self,n=32):
        return [dict(id=i+1,xpts_5gw=1+i%6,differential_leverage=i%4,price_value_score=1,form_value=2,
            recent_minutes_trend=0,minutes_security_score=73,fixture_score=40+i%55,
            underlying_score=20+i%47,role_score_raw=100-i%90,overall_ownership=i%9,
            start_probability=i%100,p60_probability=i%51,expected_minutes_raw=i%91,
            eo_excess_raw=i%10-4,projection_gap_raw=4,projection_disagreement_raw=-1,
            role_support_score=i%101) for i in range(n)]
    def test_vds_all_rows_bands_order_and_ties(self):
        for n in (1,32):
            rows=self.rows(n)
            self.env['s5_qualified']=copy.deepcopy(rows)
            for a,b in ((3250,3268),(3275,3301),(3578,3616)):
                self.runlines(a,b)
            self.assertEqual(candidate.differential_ranking(rows),self.env['s5_qualified'])
    def test_mets_all_component_scores(self):
        for n in (1,32):
            rows=self.rows(n)
            self.env['_s6_enriched']=copy.deepcopy(rows)
            for a,b in ((3997,4012),(4015,4043),(4218,4243)):
                self.runlines(a,b)
            self.assertEqual(candidate.exposure_scores(rows),self.env['_s6_enriched'])
    def test_reject_untrusted_or_incomplete_fields(self):
        r=self.rows(1)[0]
        with self.assertRaises(ValueError):candidate.differential_ranking([r,r])
        with self.assertRaises(ValueError):candidate.exposure_scores([dict(r,start_probability=float('nan'))])
        with self.assertRaises(KeyError):candidate.exposure_scores([{k:v for k,v in r.items() if k!='p60_probability'}])
