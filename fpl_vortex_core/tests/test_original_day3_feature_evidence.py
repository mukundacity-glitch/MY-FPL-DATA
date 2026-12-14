from datetime import datetime,timedelta,timezone
import unittest
from fpl_vortex_core.ingestion.original_day3_feature_evidence import capture_role_inputs,live_role,build_evidence,availability

class RoleEvidence(unittest.TestCase):
    def sample(self):
        return (dict(events=[dict(id=1,deadline_time='2026-08-01T11:00:00Z',data_checked=True),
                            dict(id=2,deadline_time='2026-08-08T11:00:00Z',data_checked=False)],
                    teams=[dict(id=1,name='A'),dict(id=2,name='B')],
                    element_types=[dict(id=2,singular_name_short='DEF')],
                    elements=[dict(id=100,code=101,team=1,minutes=75,defensive_contribution=11,element_type=2,
                                   web_name='Test',now_cost=50,status='a')]),[
                        dict(id=2,event=1,team_h=1,team_a=2,kickoff_time='2026-08-01T14:00:00Z',started=True,finished=True)],
                    {1:{'elements':[dict(id=100,stats=dict(minutes=75,starts=1,defensive_contribution=11),
                                         explain=[dict(fixture=2,stats=[dict(identifier='minutes',value=75),
                                                                      dict(identifier='defensive_contribution',points=2)])])]}})
    def test_detects_stale_or_misdated_live_rows(self):
        now=datetime.now(timezone.utc)
        for source in [now+timedelta(seconds=1),now-timedelta(hours=1)]:
            with self.assertRaisesRegex(ValueError,'stale official FPL'):
                capture_role_inputs(load=lambda k:(b'{}',now,source),clock=lambda:now)
    def test_original_role_and_defcon_from_fixture_explain(self):
        b,f,l=self.sample()
        s=build_evidence(b,f,l,'2026-08-02T00:00:00Z')
        self.assertEqual(live_role(s,100),dict(mean=75,app=1,p60=1,start=1,sample=1))
        self.assertAlmostEqual(s['players'][100]['rate90'],13.2)
        l[1]['elements'][0]['stats']['minutes']=73
        with self.assertRaisesRegex(RuntimeError,'minutes do not reconcile'):build_evidence(b,f,l,'2026-08-02T00:00:00Z')
    def test_ambiguous_status_not_assumed_fit(self):
        self.assertEqual(availability({'status':'a','chance_of_playing_next_round':0}),(None,'CONFLICTING_AVAILABILITY'))

    def test_capture_with_complete_schedule_and_zero_history_preseason(self):
        import json
        now=datetime(2026,7,31,tzinfo=timezone.utc)
        b,f,_=self.sample()
        b["events"]=[dict(id=i,deadline_time=(now+timedelta(days=7*i)).isoformat(),is_next=i==1,data_checked=False) for i in range(1,39)]
        b["teams"]=[dict(id=i,name=str(i)) for i in range(1,21)]
        b["elements"][0].update(minutes=0,defensive_contribution=0)
        f=[dict(id=100*a+h,event=1+(a+h)%38,team_h=h,team_a=a,started=False,finished=False) for a in range(1,21) for h in range(1,21) if h!=a]
        calls={}
        def load(k):
            calls[k]=calls.get(k,0)+1
            return json.dumps(b if k=='bootstrap-static/' else f).encode(),now,now
        r=capture_role_inputs(load=load,clock=lambda:now)
        self.assertEqual((r["history_gws"],r["target_gw"],r["rows"][0]["role"]["mean"]),([],1,0))
        self.assertEqual(calls,{'bootstrap-static/':2,'fixtures/':2})
        calls.clear()
        def changed(k):
            if k=="bootstrap-static/" and calls.get(k):b["elements"][0]["now_cost"]+=1
            return load(k)
        with self.assertRaisesRegex(ValueError,'source changed'):capture_role_inputs(load=changed,clock=lambda:now)

    def pending_sample(self):
        b,f,live=self.sample()
        b["events"].append(dict(id=3,deadline_time="2026-08-15T11:00:00Z",data_checked=False))
        b["elements"][0].update(minutes=165,defensive_contribution=23,starts=2)
        f.append(dict(id=3,event=2,team_h=1,team_a=2,kickoff_time="2026-08-08T14:00:00Z",
                      started=True,finished=False,finished_provisional=True))
        pending={2:{"elements":[dict(id=100,stats=dict(minutes=90,starts=1,defensive_contribution=12))]}}
        return b,f,live,pending

    def test_pending_round_excluded_but_reconciled(self):
        b,f,live,pending=self.pending_sample()
        cutoff="2026-08-09T00:00:00Z"
        with self.assertRaisesRegex(RuntimeError,"not verified final"):
            build_evidence(b,f,live,cutoff)
        snapshot=build_evidence(b,f,live,cutoff,pending_live_events=pending)
        self.assertEqual(snapshot["history_gameweeks"],[1])
        self.assertEqual(snapshot["excluded_history_gameweeks"],[2])
        self.assertEqual(snapshot["excluded_history_fixture_ids"],[3])
        self.assertEqual(snapshot["players"][100]["minutes"],75)
        self.assertEqual(snapshot["players"][100]["actions"],11)
        self.assertEqual(snapshot["players"][100]["starts"],1)
        self.assertEqual(live_role(snapshot,100),dict(mean=75,app=1,p60=1,start=1,sample=1))

    def test_pending_missing_or_inconsistent_totals_fail_closed(self):
        b,f,live,pending=self.pending_sample()
        cutoff="2026-08-09T00:00:00Z"
        with self.assertRaisesRegex(RuntimeError,"Pending event history"):
            build_evidence(b,f,live,cutoff,pending_live_events={})
        pending[2]["elements"][0]["stats"]["minutes"]=89
        with self.assertRaisesRegex(RuntimeError,"season minutes conflict"):
            build_evidence(b,f,live,cutoff,pending_live_events=pending)

    def test_mixed_status_round_excluded_as_whole(self):
        b,f,live,pending=self.pending_sample()
        f.append(dict(id=4,event=2,team_h=2,team_a=1,kickoff_time="2026-08-10T14:00:00Z",
                      started=True,finished=True))
        snapshot=build_evidence(b,f,live,"2026-08-11T00:00:00Z",pending_live_events=pending)
        self.assertEqual(snapshot["excluded_history_fixture_ids"],[3,4])
        self.assertEqual(snapshot["history_gameweeks"],[1])
        self.assertEqual(snapshot["players"][100]["minutes"],75)

    def test_completed_but_unlocked_round_is_not_settled(self):
        b,f,live,pending=self.pending_sample()
        f[-1].update(finished=True)
        snapshot=build_evidence(b,f,live,"2026-08-09T00:00:00Z",pending_live_events=pending)
        self.assertEqual(snapshot["history_gameweeks"],[1])
        self.assertEqual(snapshot["excluded_history_gameweeks"],[2])

    def test_capture_pending_round_full_schedule(self):
        import json
        now=datetime(2026,8,9,tzinfo=timezone.utc)
        b,f,live,pending=self.pending_sample()
        b["events"]=[dict(id=i,deadline_time=(datetime(2026,8,1,11,tzinfo=timezone.utc)+timedelta(days=7*(i-1))).isoformat(),
                          is_next=i==3,data_checked=i==1) for i in range(1,39)]
        b["teams"]=[dict(id=i,code=i,name=str(i)) for i in range(1,21)]
        f[1].update(team_h=2,team_a=1)
        f.extend(dict(id=100*a+h,event=3+(a+h)%36,team_h=h,team_a=a,started=False,finished=False,
                      kickoff_time=None) for a in range(1,21) for h in range(1,21)
                 if h!=a and (h,a) not in ((1,2),(2,1)))
        responses={"bootstrap-static/":b,"fixtures/":f,"event/1/live/":live[1],
                   "event/2/live/":pending[2]}
        def load(k):
            return json.dumps(responses[k]).encode(),now,now
        result=capture_role_inputs(load=load,clock=lambda:now,include_raw_observations=True,
                                   allow_pending_history=True)
        self.assertEqual(result["history_gws"],[1])
        self.assertEqual(result["excluded_history_gameweeks"],[2])
        self.assertEqual(set(result["settled_events"]),{1})
        self.assertEqual(result["rows"][0]["season_minutes"],75)
        self.assertEqual(result["rows"][0]["season_starts"],1)
        self.assertIn("event/2/live/",result["source_sha256"])
