import gzip, hashlib, json, math, unittest
from pathlib import Path
from fpl_vortex_core.adapters.day2_fixture_quality import fixture_quality
from fpl_vortex_core.adapters.day2_risk import SOURCE_SHA256

class FixtureParity(unittest.TestCase):
    def test_full_archive_deadlines_all_clubs_roles(self):
        root=Path(__file__).resolve().parents[2]
        src=(root/"legacy_benchmarks/v1/notebooks/DAY2_source.ipynb").read_bytes()
        self.assertEqual(hashlib.sha256(src).hexdigest(),SOURCE_SHA256)
        code=''.join(json.loads(src)['cells'][4]['source']).splitlines()
        raw=(root/"fpl_vortex_core/tests/fixtures/independent_archive_4a18831.json.gz").read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),"4a18831a1d109ef92b549223c6ef0f06776fa1d0d45b56460041104096d4b707")
        archive=json.loads(gzip.decompress(raw))
        teams, fixtures=archive["bootstrap"]["teams"],archive["fixtures"]
        for gw in (15,37,38):
            e=dict(_s5_math=math,_s5_team_by_id={t["id"]:t for t in teams},
                   _s2_fixtures=fixtures,_s5_horizon_gws=list(range(gw,min(gw+4,38)+1)))
            for a,b in ((3275,3284),(3317,3377)):
                exec('\n'.join(code[a-1:b]),e)
            for t in teams:
                for role in ("GKP","DEF","MID","FWD"):
                    self.assertEqual(fixture_quality(teams,fixtures,team_id=t["id"],position=role,start_gameweek=gw),
                                     e["_s5_fixture_score_for_player"]({"team_id":t["id"],"pos":role}))
    def test_double_blank_missing_strength_and_duplicates(self):
        teams=[dict(id=i,name=str(i)) for i in range(1,4)]
        games=[dict(id=1,event=15,team_h=1,team_a=2,team_h_difficulty=1),
               dict(id=2,event=15,team_h=3,team_a=1,team_a_difficulty=5),
               dict(id=3,event=None,team_h=1,team_a=3)]
        def run(f,gw):return fixture_quality(teams,f,team_id=1,position="DEF",start_gameweek=gw)
        self.assertEqual(run(games,15),(56.,[32.,80.],["GW15 3 A","GW15 2 H"]))
        self.assertEqual(run(games,16),(0.,[],[]))
        with self.assertRaises(ValueError):run([games[0],games[0]],15)
