import tempfile,unittest,json
from pathlib import Path
from datetime import datetime,timezone
from PIL import Image
from dashboard import *
class TestDashboard(unittest.TestCase):
    def setUp(self):
        self.folder=ROOT/'data/seed'; self.m,self.raw=model_snapshot(self.folder); self.players=normalized(model=self.raw); self.fixtures=load(self.folder/'fixtures_raw.json')
    def test_snapshot(self):
        self.assertEqual(len(self.players),675); self.assertEqual(len({p['id'] for p in self.players}),675); self.assertTrue(all(p['source']=='Vortex' for p in self.players))
        with self.assertRaises(ValueError):model_snapshot(self.folder,14,now=datetime(2026,12,1,tzinfo=timezone.utc))
    def test_report(self):
        r=make_reports(self.players,self.fixtures,13,12,'Archived','Vortex',load(self.folder/'team_fdr.json'))
        self.assertEqual(list(r),SHEETS); self.assertEqual(len(r['Player Data']['rows']),675); self.assertEqual(len(r['Team Form - Last 5']['rows']),20); self.assertEqual(len(r['Fixture Difficulty']['rows']),20)
        self.assertEqual(len(r['Price Watch']['rows']),0); self.assertEqual(len(r['Top 100 Template']['rows']),0)
        self.assertTrue(all(x[6]>=60 for x in r['Transfer Picks']['rows']))
        self.assertEqual([x[5] for x in r['Player xPts']['rows']],sorted([x[5] for x in r['Player xPts']['rows']],reverse=True))
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'xpts.png'; graphic(p,r['Player xPts']); self.assertEqual(Image.open(p).size,(1600,1120)); self.assertEqual(len(social_panel(r['Player Data'])['rows']),12)
    def test_official_fallback(self):
        teams=[{'id':1,'name':'Arsenal','short_name':'ARS','code':3}]; p={'id':1,'web_name':'Player','team':1,'element_type':3,'now_cost':50,'ep_next':'4.5','expected_goals':'2.5','expected_assists':'1.5','cost_change_event':1,'cost_change_start':2,'transfers_in_event':100,'transfers_out_event':25}
        x=normalized({'teams':teams,'elements':[p]})[0]; self.assertEqual(x['xpts'],4.5); self.assertEqual(x['source'],'FPL ep_next'); self.assertIsNone(x['xmin']); self.assertEqual(x['gw_change'],.1); self.assertEqual(x['net_transfers'],75); self.assertEqual(x['xgi'],4)
    def test_fixture_blanks_doubles(self):
        teams={1:'A',2:'B',3:'C'}; fixtures=[{'event':13,'team_h':1,'team_a':2,'team_h_difficulty':2,'team_a_difficulty':4},{'event':13,'team_h':3,'team_a':1,'team_h_difficulty':3,'team_a_difficulty':3}]; h,rows=fixture_board(teams,fixtures,13); a=next(r for r in rows if r[1]=='A'); self.assertEqual(a[-1],2);self.assertIn(' / ',a[2]);self.assertEqual(a[3],'BLANK');self.assertEqual(a[-2],2.5)
    def test_locked_gameweek(self):
        data={'events':[{'id':12,'deadline_time':'2026-11-20T12:00:00Z','finished':True},{'id':13,'deadline_time':'2026-11-29T12:00:00Z','finished':False},{'id':14,'deadline_time':'2026-12-02T12:00:00Z','finished':False}]}
        self.assertEqual(latest_locked_gameweek(data,datetime(2026,12,1,tzinfo=timezone.utc)),13)
    def test_elite_api(self):
        from unittest.mock import patch
        players=[{'id':i} for i in range(1,18)]
        def api(path,params=None):
            if path=='leagues-classic/314/standings/':
                start=(params['page_standings']-1)*50+1
                return {'standings':{'results':[{'entry':i} for i in range(start,start+50)]}}
            if path.endswith('/picks/'):
                return {'picks':[{'element':i,'position':i,'multiplier':2 if i==1 else 1 if i<=11 else 0,'is_captain':i==1} for i in range(1,16)]}
            if path.endswith('/transfers/'):
                return [{'event':13,'element_in':1,'element_out':16},{'event':13,'element_in':1,'element_out':17},{'event':14,'element_in':2,'element_out':1}]
            raise AssertionError(path)
        now=datetime(2026,12,1,15,tzinfo=timezone.utc)
        with patch('dashboard.get',side_effect=api) as mock:
            x=elite_reports(players,13,now=now); self.assertEqual(mock.call_count,202)
            self.assertEqual(x['own'][1],100);self.assertEqual(x['in'][1],100);self.assertEqual(x['captains'][1],100);self.assertEqual(x['eo'][1],200);self.assertNotIn(2,x['in']);self.assertEqual(x['starts'][11],100);self.assertNotIn(12,x['starts'])
            self.assertEqual(elite_reports(players,13,cache=x,now=now),x);self.assertEqual(mock.call_count,202)
    def test_incomplete_elite_sample(self):
        from unittest.mock import patch
        with patch('dashboard.get',return_value={'standings':{'results':[{'entry':i} for i in range(1,51)]}}):
            with self.assertRaises(ValueError):elite_reports([{'id':1}],13)
    def test_price_report(self):
        players=self.players[:3]
        for p,delta,net in zip(players,[.1,-.1,0],[500,-500,1000]):p.update(gw_change=delta,season_change=delta,net_transfers=net)
        r=make_reports(players,[],13,12,'Test','FPL',live=True)['Price Watch']['rows']
        self.assertEqual([x[8] for x in r],['Confirmed rise','Transfer activity','Confirmed fall'])
        self.assertEqual([x[5] for x in r],[.1,0,-.1])
        self.assertTrue(all(x[11] is None and x[12] is None for x in r))
    def test_media_default_and_cache(self):
        import io,os
        from unittest.mock import patch,Mock
        buf=io.BytesIO(); Image.new('RGBA',(40,50),'red').save(buf,format='PNG')
        def response(url,**kwargs):
            r=Mock(); r.content=(b'<svg xmlns="http://www.w3.org/2000/svg" width="50" height="50"><rect width="50" height="50" fill="#00f"/></svg>' if url.endswith('.svg') else buf.getvalue()); return r
        ps=[{'name':'Player','club':'Club','player_code':123,'team_code':14}]
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'PLAYER_IMAGES':''}), patch('dashboard.requests.get',side_effect=response) as mock:
            result=fetch_media(ps,{('Player','Club')},tmp)
            self.assertTrue(all(result.values())); self.assertEqual(mock.call_count,2)
            self.assertIn('/premierleague25/badges/14.svg',mock.call_args_list[0].args[0] if 'badges' in mock.call_args_list[0].args[0] else mock.call_args_list[1].args[0]); self.assertIn('/110x140/123.png',str(mock.call_args_list))
            self.assertTrue(all(fetch_media(ps,{('Player','Club')},tmp).values())); self.assertEqual(mock.call_count,2)
            report=panel('TEST','Illustrative test',['Player','Club'],[['Player','Club']]); target=Path(tmp)/'preview.png'; graphic(target,report,result)
            with Image.open(target) as im: self.assertEqual(im.size,(1600,1120))
    def test_required_portrait_overrides_disabled_setting(self):
        from unittest.mock import patch
        p={'name':'Player','club':'Club','player_code':123,'team_code':14}
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'PLAYER_IMAGES':'0'}), patch('dashboard.requests.get',side_effect=requests.ConnectionError('offline')) as mock:
            result=fetch_media([p],{('Player','Club')},tmp,required_portraits={('Player','Club')})
            self.assertIn(('player','Player','Club'),result)
            self.assertTrue(any('/110x140/123.png' in c.args[0] for c in mock.call_args_list))
    def test_media_missing_safe(self):
        from unittest.mock import patch
        ps=[{'name':'Player','club':'Club','player_code':123,'team_code':14}]
        with tempfile.TemporaryDirectory() as tmp, patch('dashboard.requests.get',side_effect=requests.ConnectionError('offline')):
            result=fetch_media(ps,{('Player','Club')},tmp); self.assertTrue(all(v is None for v in result.values())); self.assertEqual(list(Path(tmp).iterdir()),[])
if __name__=='__main__':unittest.main()
