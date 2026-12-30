import ast,json,unittest
from pathlib import Path
import numpy as np
import pandas as pd
from fpl_vortex_core.adapters.day3_player_rates import player_rates

class Rates(unittest.TestCase):
    def setUp(self):
        self.ms=[dict(season_label="2025-26",match_id="a-prem-b",player_code=p,historical_position="FORWARD",match_date="2025-01-01T00:00:00Z",xg=x,xa=.2,saves=0,minutes_played=90) for p,x in [(1,1.2),(2,.2)]]
        self.sh=[dict(season_label="2025-26",match_id="a-prem-b",player_code=1,xg=.7,shot_index=0,situation="Penalty")]
        self.opts=dict(shot_coverage={("2025-26","a-prem-b")},roster={1:"FWD",2:"FWD",3:"FWD"},cutoff="2025-04-01T00:00:00Z")
    def test_original_notebook(self):
        path=Path(__file__).resolve().parents[2]/"legacy_benchmarks/v1/notebooks/DAY3_source.ipynb"
        cell="".join(json.loads(path.read_text())["cells"][18]["source"])
        env=dict(pd=pd,np=np,PHASE10_RATE_SHRINKAGE_MINUTES=900.,phase10_position_rate_priors=pd.DataFrame({"npxg_per90_prior":[.35]},index=["FWD"]))
        ns=[n for n in ast.parse(cell).body if isinstance(n,ast.FunctionDef) and n.name in {"_vx_phase10_weighted_rate","_vx_phase10_shrunk_rate"}]
        exec(compile(ast.Module(ns,[]),str(path),"exec"),env)
        out=player_rates(self.ms,self.sh,**self.opts)
        for p,x in [(1,.5),(2,.2),(3,None)]:
            df=pd.DataFrame([dict(npxg=x,minutes_played=90,recency_weight=.5)] if x is not None else [])
            expected=env["_vx_phase10_shrunk_rate"](df,"npxg","FWD","npxg_per90_prior")
            np.testing.assert_allclose([out[p][k] for k in ["npxg_per90","effective_minutes","reliability"]],expected)
    def test_missing_shot_history_and_leakage(self):
        for replacements in [dict(shot_coverage=set()),dict(cutoff=self.ms[0]["match_date"])]:
            with self.assertRaises(ValueError):
                player_rates(self.ms,self.sh,**(self.opts|replacements))
