"""Mathematical unit controls and byte-frozen, pre-deadline producer parity."""
import hashlib
import json
from pathlib import Path
import unittest

from fpl_vortex_core.adapters.original_website import OriginalWebsitePlayer

ROOT = Path(__file__).resolve().parents[2]
COVERED = (
    (12, "2026-11-27", "ead8681934ead5c8c728958951e85e4e971bb17573220d76c1391b4cc08dc4c6", 9666, 495),
    (13, "2026-12-01", "32b1cb419ba38204bbc27003495f3e06b395f6a6449dce177cc666988acf6c8a", 9580, 497),
    (14, "2026-12-05", "251bcfda016b3ce506f9f1b53767914fdb9d3bcd310f1b97e04b8752542ece47", 9602, 499),
)


def make_evidence(difficulties=(3,), status="a", ep_next="77.0"):
    player = dict.fromkeys(("goals_scored assists clean_sheets saves bonus bps defensive_contribution "
                            "yellow_cards red_cards").split(), 0)
    player.update(id=1, team=1, element_type=4, minutes=900, starts=10, status=status,
                  expected_goals="5.0", expected_assists="0.0", expected_goals_conceded="0.0",
                  ep_next=ep_next)
    # A single-position population with xG/90=0.5 means shrinkage is neutral.
    p = {"players": [player], "teams": [{"id": 1}, {"id": 2}, {"id": 3}],
         "fixtures": [dict(id=i + 1, event=11, team_h=1, team_a=i + 2,
                           team_h_difficulty=d, team_a_difficulty=3) for i, d in enumerate(difficulties)],
         "target_gameweek": 11, "completed_events": 10, "target_deadline": "2026-11-21T12:00:00Z"}
    raw = json.dumps(p, sort_keys=True, separators=(",", ":")).encode()
    return {"payload": p, "effective_at": "2026-11-20T18:00:00Z", "observed_at": "2026-11-20T18:02:00Z",
            "evidence_class": "original", "sha256": hashlib.sha256(raw).hexdigest()}


class WebsiteOriginalTests(unittest.TestCase):
    def setUp(self):
        self.model = OriginalWebsitePlayer(ROOT)

    def test_native_minutes_parity_on_all_available_pinned_controls(self):
        for gw, day, sha, checked, players in COVERED:
            with self.subTest(gameweek=gw):
                f = ROOT / f"historical_evidence/website_forecasts/2026-27/gw{gw}/{day}-typescript-mechanistic-bd2dab8069fff49a.json.gz"
                a = self.model.audit_archived_minutes(f, sha)
                self.assertEqual(a["mismatches"], [])
                self.assertEqual((a["checked"], a["players"], a["horizons"]), (checked, players, 10))

    def test_independent_forward_oracle_blank_single_double_and_suspension(self):
        # Analytic calculation outside the archived TypeScript implementation.
        p60 = .96
        p_sub = (1 - p60) * .35
        xmins = p60 * 85 + p_sub * 24
        for difficulties in [(), (3,), (1, 5)]:
            pred, = self.model.predict(make_evidence(difficulties))
            want = 0
            for d in difficulties:
                goals90 = (.75 * .5 + .25 * 0) * 1.06 * (1 + (3 - d) * .11)
                want += 2 * p60 + p_sub + goals90 * xmins / 90 * 4
            self.assertEqual(pred["fixture_count"], len(difficulties))
            self.assertAlmostEqual(pred["xpts"], round(want, 2))
            self.assertAlmostEqual(pred["expected_minutes"], xmins * len(difficulties))
        pred, = self.model.predict(make_evidence(status="s"))
        self.assertEqual((pred["xpts"], pred["expected_minutes"]), (0, 0))

    def test_official_ep_next_is_never_a_substitute(self):
        self.assertEqual(self.model.predict(make_evidence(ep_next="100.0")),
                         self.model.predict(make_evidence(ep_next="0.1")))

    def test_signed_bps_allowed_but_missing_required_fields_are_named(self):
        e = make_evidence()
        p = e["payload"]
        p["players"][0]["bps"] = -8
        def resign():
            e["sha256"] = hashlib.sha256(json.dumps(p, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        resign()
        self.assertGreater(self.model.predict(e)[0]["xpts"], 0)
        del p["players"][0]["yellow_cards"]
        resign()
        with self.assertRaisesRegex(ValueError, "player 1 model input: yellow_cards"):
            self.model.predict(e)

    def test_tamper_and_deadline_rejected(self):
        e = make_evidence()
        e["payload"]["players"][0]["minutes"] = 89
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.model.predict(e)
        e = make_evidence()
        e["observed_at"] = e["payload"]["target_deadline"]
        with self.assertRaisesRegex(ValueError, "pre-deadline"):
            self.model.predict(e)
