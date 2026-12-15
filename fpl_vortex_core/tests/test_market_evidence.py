from datetime import datetime,timezone,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import gzip,json,hashlib
from fpl_vortex_core.market_reference.evidence import capture,archive,report,URL
from fpl_vortex_core.market_reference.temporal import Snapshots
from fpl_vortex_core.ingestion.official_team_feed import coherent_pair_retry

NOW=datetime(2026,12,15,tzinfo=timezone.utc)
BOOT=dict(teams=[dict(id=1,name="Alpha"),dict(id=2,name="Beta")],
 events=[dict(id=1,deadline_time="2026-08-15T12:00:00Z"),dict(id=2,deadline_time="2026-12-19T12:00:00Z")])
GAMES=[dict(id=2,event=2,team_h=1,team_a=2,kickoff_time="2026-12-19T15:00:00Z",started=False,finished=False)]
RAW=("Div,Date,Time,HomeTeam,AwayTeam,AvgH,AvgD,AvgA,Avg>2.5,Avg<2.5\n"
 "E0,19/12/2026,15:00,Alpha,Beta,2.1,3.4,3.6,1.9,2.0\n").encode()
class EvidenceTests(TestCase):
 def test_strict_deadline_and_duplicate_rejection(self):
  self.assertEqual(len(capture(BOOT,GAMES,RAW,NOW)["matches"]),1)
  self.assertEqual(capture(BOOT,GAMES,RAW,datetime(2026,12,19,12,tzinfo=timezone.utc))["matches"],[])
  self.assertEqual(capture(BOOT,GAMES,RAW+RAW.splitlines(keepends=True)[1],NOW)["matches"],[])
 def test_archive_idempotence_and_pair(self):
  with TemporaryDirectory() as tmp:
   store=Snapshots(Path(tmp)/"odds")
   p=capture(BOOT,GAMES,RAW,NOW)
   rc=archive(store,p,NOW)
   self.assertEqual(rc,archive(store,p,NOW+timedelta(hours=1)))
   with self.assertRaises(ValueError): archive(store,p,datetime(2026,12,20,tzinfo=timezone.utc))
   folder=Path(tmp)/"forecast_archive/selected/2026-27";folder.mkdir(parents=True)
   payload=dict(metadata=dict(season="2026-27",start_gameweek=2,calculated_at=NOW.isoformat(),target_deadline="2026-12-19T12:00:00Z",forecast_sha256="test"),
      fixtures=[dict(fixture_id=2,gameweek=2,home_team_id=1,away_team_id=2,model_lambda_home=2.,model_lambda_away=.8)])
   raw=json.dumps(payload,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
   (folder/"gw02.json.gz").write_bytes(gzip.compress(json.dumps(dict(payload=payload,sha256=hashlib.sha256(raw).hexdigest())).encode()))
   closing=dict(metadata=dict(season="2026-27"),matches=[])
   result=report(BOOT,GAMES,closing,store,tmp,NOW+timedelta(hours=1))
   self.assertEqual(result["metadata"]["predeadline_paired_fixture_count"],1)
   self.assertEqual(result["metadata"]["next_market_covered"],1)
   self.assertEqual(result["metadata"]["historical_paired_fixture_count"],0)
   self.assertIsNone(result["closing_xg_errors"]["market"])
 def test_retry_preserves_hard_validation(self):
  with patch("fpl_vortex_core.ingestion.official_team_feed.coherent_pair",side_effect=[ValueError("Official FPL observations are stale or too far apart"),("b","f")]) as fn:
   self.assertEqual(coherent_pair_retry(pause=lambda _:None),("b","f"))
   self.assertEqual(fn.call_count,2)
  with patch("fpl_vortex_core.ingestion.official_team_feed.coherent_pair",side_effect=ValueError("bad schema")) as fn:
   with self.assertRaisesRegex(ValueError,"bad schema"): coherent_pair_retry(pause=lambda _:None)
   self.assertEqual(fn.call_count,1)
