"""Offline V5 source identity and snapshot admission tests."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha1
from pathlib import Path
import unittest

from fpl_vortex_core.adapters import portable_v5 as runner
from fpl_vortex_core.adapters import _portable_v5_math as original
from fpl_vortex_core.adapters import _portable_v5_fdr as original_fdr

ROOT = Path(__file__).resolve().parents[2]


def snapshot():
    start = datetime(2026, 8, 15, 12, tzinfo=timezone.utc)
    deadline = start + timedelta(weeks=37)
    now = deadline - timedelta(hours=1)
    events = [dict(id=g, deadline_time=(start + timedelta(weeks=g-1)).isoformat(),
                   is_next=g == 38) for g in range(1, 39)]
    teams = [dict(id=t, code=100+t) for t in range(1, 21)]
    players = [dict(id=t, team=t, element_type=(t-1)%4+1, minutes=900,
                    starts=10, status="a", ep_next="4.5", expected_goals="3",
                    expected_assists="2", bonus=10, defensive_contribution_hits=5)
               for t in range(1, 21)]
    fixtures, rows = [], []
    for h in range(1, 21):
        for a in range(1, 21):
            if h == a:
                continue
            future = h % 2 == 1 and a == h+1
            fid = len(fixtures)+1
            kickoff = (deadline + timedelta(hours=2) if future else start).isoformat()
            fixtures.append(dict(id=fid, event=38 if future else 37,
                                 team_h=h, team_a=a, kickoff_time=kickoff,
                                 finished=not future, started=not future))
            if future:
                for t, opp, venue in ((h,a,"H"), (a,h,"A")):
                    rows.append(dict(fixture_id=fid, team_id=t, opponent_id=opp,
                                     venue=venue, gameweek=38, kickoff=kickoff,
                                     status="current research forecast",
                                     attack_fdr=3, defence_fdr=4, overall_fdr=3.5,
                                     projected_goals=1.5, cs_probability=.3))
    stamp = now.isoformat()
    return dict(as_of=stamp, official_observed_at=stamp,
                bootstrap=dict(events=events, teams=teams, elements=players),
                fixtures=fixtures, fdr=dict(execution_mode="live", stale=False,
                as_of_utc=stamp, prediction_as_of_utc=stamp, generated_at_utc=stamp,
                teams=deepcopy(teams), rows=rows))


class PortableV5Tests(unittest.TestCase):
    def run_model(self, data):
        return runner.run_snapshot(data, model_id=runner.MODEL_ID)

    def test_exact_source_blobs(self):
        for module, pin in ((original, runner.MODEL_BLOB), (original_fdr, runner.FDR_BLOB)):
            raw = Path(module.__file__).read_bytes()
            self.assertEqual(sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest(), pin)
        self.assertEqual(Path(original.__file__).read_bytes(),
                         (ROOT/"legacy_benchmarks/v2/website/portable_v5_player_math.py").read_bytes())

    def test_original_kernel_and_weekly_identity(self):
        data = snapshot()
        out = self.run_model(data)
        self.assertEqual(out["metadata"]["model_id"], "VORTEX calibrated xPts v5")
        self.assertEqual(out["metadata"]["scope"], "research_snapshot_replay")
        self.assertFalse(out["metadata"]["production_release_enabled"])
        self.assertEqual(out["metadata"]["through_gameweek"], 38)
        self.assertEqual(len(out["player_fixture"]), 20)
        self.assertEqual(len(out["player_gameweek"]), 20)
        self.assertEqual(out, self.run_model(data))
        teams = {t["id"]: t for t in data["bootstrap"]["teams"]}
        players = {p["id"]: p for p in data["bootstrap"]["elements"]}
        fixtures = {f["id"]: f for f in data["fixtures"]}
        fdr = original_fdr.validated_rows(data["fdr"], data["fixtures"], teams,
                                         now=original_fdr.instant(data["as_of"]))
        for row, week in zip(out["player_fixture"], out["player_gameweek"], strict=True):
            p = players[row["player_id"]]
            tid = p["team"]
            match = fixtures[row["fixture_id"]]
            home = tid == match["team_h"]
            opp = match["team_a"] if home else match["team_h"]
            ctx = fdr[match["id"], tid]
            mins, _, _ = original.xmins_estimate(p)
            expected = original.fixture_projection(p, teams[tid], teams[opp], ctx["fdr"],
                                                   mins, home, True, ctx)
            self.assertEqual(row["expected_minutes"], mins)
            self.assertEqual(row["xpts"], expected["xpts"])
            self.assertEqual(row["components"], expected["components"])
            self.assertEqual(week["xpts"], row["xpts"])

    def test_model_selection_fails_closed(self):
        for bad in ("V4", "VORTEX-V3-LIVE-ROLE-VERIFIED-DEFCON"):
            with self.assertRaisesRegex(ValueError, "Requested model unavailable"):
                runner.run_snapshot(snapshot(), model_id=bad)

    def test_missing_or_duplicate_context_rejected(self):
        for duplicate in (False, True):
            d = snapshot()
            row = d["fdr"]["rows"].pop()
            if duplicate:
                d["fdr"]["rows"].extend([row,row])
            with self.assertRaisesRegex(ValueError, "Canonical V5 FDR unavailable"):
                self.run_model(d)

    def test_old_or_future_input_rejected(self):
        for key, hours in (("official_observed_at",-1), ("as_of_utc",1),
                           ("prediction_as_of_utc",-13)):
            d = snapshot()
            target = d if key == "official_observed_at" else d["fdr"]
            target[key] = (original_fdr.instant(d["as_of"])+timedelta(hours=hours)).isoformat()
            with self.assertRaises(ValueError):
                self.run_model(d)

    def test_unassigned_fixtures_are_not_zero_forecasts(self):
        d = snapshot()
        fx = next(f for f in d["fixtures"] if f["event"] == 38)
        fx["event"] = None
        fx["kickoff_time"] = None
        out = self.run_model(d)
        for r in out["player_gameweek"]:
            if r["team_id"] in (fx["team_h"],fx["team_a"]):
                self.assertEqual(r["coverage"], "pending")
                self.assertIsNone(r["xpts"])
                self.assertIsNone(r["expected_minutes"])

    def test_duplicate_player_and_wrong_deadline_rejected(self):
        d = snapshot()
        d["bootstrap"]["elements"].append(d["bootstrap"]["elements"][0])
        with self.assertRaisesRegex(ValueError,"duplicate player"):
            self.run_model(d)
        d = snapshot()
        d["bootstrap"]["events"][-1]["is_next"] = False
        with self.assertRaisesRegex(ValueError,"earliest future"):
            self.run_model(d)
