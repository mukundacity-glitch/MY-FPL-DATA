import unittest
import gzip
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from fpl_vortex_core.benchmark.fdr_cycle import canonical
from fpl_vortex_core.benchmark.player_cycle import verify_player_score
from fpl_vortex_core.benchmark.player_cycle import score_player_estimates


class PlayerCycleTests(unittest.TestCase):
    def test_pairs_use_identical_players_and_preserve_missing_outcomes(self):
        t = "2026-12-05T11:00:00Z"
        m=dict(gameweek=14,model="test",observed_at="2026-12-05T07:00:00Z",
               generated_at="2026-12-05T07:30:00Z",target_deadline=t,
               availability="means_only_no_distributions",production_release_enabled=False)
        p=dict(gameweek=14, xpts=4.5, official_ep_next=3.0, expected_minutes=76.,position="DEF")
        f=dict(metadata=m,players=[dict(p,player_id=1),dict(p,player_id=2),dict(p,player_id=3,official_ep_next=None)])
        event=dict(id=14,finished=True,data_checked=True,deadline_time=t)
        actual=dict(elements=[dict(id=i,stats=dict(total_points=6,minutes=90)) for i in (1,3,4)])
        result=score_player_estimates(f,event=event,outcomes=actual,settled_at="2026-12-07T08:00:00Z")
        self.assertEqual(result["paired"]["matched"],1)
        self.assertEqual(result["paired"]["model_mae"],1.5)
        self.assertEqual(result["paired"]["official_mae"],3)
        self.assertEqual(result["minutes_matched"],2)
        self.assertEqual(result["coverage"],{"no_official_outcome":1,"no_pre_deadline_comparator":1})
        self.assertEqual(result["unforecast_official_players"],1)
        self.assertFalse(result["promotion_allowed"])
        self.assertIsNone(score_player_estimates(f,event={**event,"data_checked":False},
                      outcomes=actual,settled_at="2026-12-07T08:00:00Z"))

    def test_existing_receipt_must_match_frozen_outcomes(self):
        key = "b" * 64
        deadline = "2026-12-05T11:00:00Z"
        settled = "2026-12-07T08:00:00Z"
        meta = dict(gameweek=14, model="test", observed_at="2026-12-05T07:00:00Z",
                    generated_at="2026-12-05T07:30:00Z", target_deadline=deadline,
                    availability="means_only_no_distributions", production_release_enabled=False)
        forecast = dict(metadata=meta, players=[dict(player_id=1, gameweek=14, xpts=3.0,
                         official_ep_next=2.0, expected_minutes=80.0, position="DEF")])
        event = dict(id=14, finished=True, data_checked=True, deadline_time=deadline)
        source = dict(effective_at=settled)
        outcomes = dict(event=event, source=source, elements=[dict(id=1, stats=dict(total_points=6, minutes=90))])
        fixed = canonical(outcomes)
        digest = hashlib.sha256(fixed).hexdigest()
        result = score_player_estimates(forecast, event=event, outcomes=outcomes, settled_at=settled)
        receipt = dict(result, forecast_sha256=key, settlement=source, settlement_sha256=digest)
        with TemporaryDirectory() as d:
            folder = Path(d)
            (folder / "outcomes").mkdir()
            payload = folder / "outcomes" / (digest + ".json.gz")
            payload.write_bytes(gzip.compress(fixed))
            path = folder / "receipt.json"
            path.write_bytes(canonical(receipt))
            verify_player_score(folder, key, forecast, path)
            path.write_bytes(canonical({**receipt, "minutes_mae":0}))
            with self.assertRaisesRegex(ValueError, "failed independent recalculation"):
                verify_player_score(folder, key, forecast, path)
            path.write_bytes(canonical(receipt))
            payload.write_bytes(gzip.compress(b"{}"))
            with self.assertRaisesRegex(ValueError, "outcome changed"):
                verify_player_score(folder, key, forecast, path)
