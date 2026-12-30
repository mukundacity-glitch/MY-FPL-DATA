"""Cross-language shadow parity plus independent exhaustive optimality oracle."""
import hashlib
import itertools
import json
import random
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from fpl_vortex_core.adapters.website_chip_opportunities import plan_chip_opportunities as plan

SOURCE=Path(__file__).resolve().parents[2]/'legacy_benchmarks/v1/website/src/lib/repoModel'
HASHES={'strategyEngine':'29efb4198f8b219239816af314a61e25ded3a99130c7e333715a820ff775bca4',
        'seasonRules':'304fc5c20c994aace4e5b8cf0be2b6068ae29df6ddc7fbe75894bc447d9c008d',
        'scoring':'63085b49c259aaf1dd0903b31cec1ac9e14cbf3d093bb38ec843b5c484fcc0a9'}
def option(g,c,p,k=0):
    return dict(gw=g,chip=c,estimatedIncrementalPoints=p,costOfFutureOption=k)

def cases():
    rng=random.Random(202627)
    return [[option(rng.choice([1,17,18,19,20,21,37,38]),rng.choice(['fh','bb','tc','wc']),
                    rng.randint(-3,10),rng.randint(0,4)) for _ in range(7)] for _ in range(32)]

class WebsiteChip(unittest.TestCase):
    def test_exhaustive_all_subsets(self):
        for opportunities in cases():
            best=0
            for n in range(1,len(opportunities)+1):
                for sub in itertools.combinations(opportunities,n):
                    if len({o['gw'] for o in sub})!=n or len({(o['gw']<=19,o['chip']) for o in sub})!=n:continue
                    fhs={o['gw'] for o in sub if o['chip']=='fh'}
                    if 1 in fhs or any(g+1 in fhs for g in fhs): continue
                    best=max(best,sum(o['estimatedIncrementalPoints']-o['costOfFutureOption'] for o in sub))
            self.assertEqual(sum(o['netExpectedGain'] for o in plan('2026-27',opportunities)),best)
    def test_reserved(self):
        ops=[option(19,'fh',10),option(18,'fh',3),option(20,'bb',22)]
        self.assertEqual(plan('2026-27',ops,[{'gw':20,'chip':'fh'}]),
                         [{'gw':18,'chip':'fh','netExpectedGain':3}])
        with self.assertRaises(ValueError):plan('2025-26',[])
        with self.assertRaises(ValueError):plan('2026-27',[],[{'gw':1,'chip':'fh'}])
        with self.assertRaises(ValueError):plan('2026-27',[option(21,'bb',float('nan'))])
    def test_original_typescript(self):
        corpus=cases()+[[option(18,'wc',4.125),option(19,'fh',2.25),option(20,'fh',4.0)]]
        with tempfile.TemporaryDirectory() as d:
            for name,digest in HASHES.items():
                raw=(SOURCE/(name+'.ts')).read_bytes()
                self.assertEqual(hashlib.sha256(raw).hexdigest(),digest)
                (Path(d)/(name+'.ts')).write_bytes(raw)
            (Path(d)/'package.json').write_text('{"type":"module"}')
            js="""import {registerHooks} from 'node:module';import {readFileSync} from 'node:fs';
registerHooks({resolve(s,c,next){return next(s.startsWith('./')&&!s.endsWith('.ts')?s+'.ts':s,c)}});
const {planChipOpportunities}=await import('./strategyEngine.ts');
console.log(JSON.stringify(JSON.parse(readFileSync(0,'utf8')).map(rows=>planChipOpportunities(rows))));"""
            result=subprocess.run([shutil.which('node') or 'node','--input-type=module','-e',js],cwd=d,
                    input=json.dumps(corpus),text=True,capture_output=True,check=True,timeout=30)
        self.assertEqual(json.loads(result.stdout),[plan('2026-27',ops) for ops in corpus])
