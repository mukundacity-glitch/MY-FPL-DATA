from copy import deepcopy
from dataclasses import replace
from datetime import datetime
import gzip
from hashlib import sha256
import json
import unittest

from vortex_math import metrics
from vortex_math.release import EditionError, FdrPins, open_fdr_rehearsal, verify_engine_policy

CLOCK = datetime.fromisoformat("2026-12-20T05:15:00Z")
DEADLINE = "2026-12-26T11:00:00Z"
BASE = dict(season="2026-27", gameweek=17, deadline=DEADLINE, now=CLOCK)
PROVIDER = "b" * 40


def as_json(value):
    return json.dumps(value, allow_nan=False, sort_keys=True).encode()


def payloads():
    policy = {
        "policy_schema": 1, "canonical_repository": "mukundacity-glitch/MY-FPL-DATA",
        "target_engine": dict(package="vortex_math", initial_candidate_version=metrics.VERSION,
                              candidate_ref="research/unified-math-v6"),
        "activation": dict(production_release_enabled=False, consumer_migration_enabled=False,
                           runtime_enforcement_installed=False, require_per_consumer_release_receipt=True),
        "archive": dict(baseline_commit="a"*40, production_use_after_cutover=False,
                        automatic_fallback_allowed=False, automatic_rollback_to_legacy_allowed=False),
        "consumers_after_cutover": dict(local_canonical_math_allowed=False,
                                       legacy_math_import_allowed=False, silent_fallback_allowed=False),
    }
    receipt = {
        "schema_version": 1, "scope": "verified_live_draft_no_consumer_activation",
        "season": "2026-27", "start_gameweek": 17, "through_gameweek": 18,
        "engine_commit": "e"*40, "provider_commit": PROVIDER, "run_id": "123", "run_attempt": "2",
        "forecast_sha256": "c"*64, "source_sha256": {"bootstrap-static/": "d"*64, "fixtures/": "9"*64},
        "target_deadline": DEADLINE, "calculated_at": "2026-12-20T05:00:00Z",
        "rows": {"team_fixture": 2},
    }
    target_rows = []
    official = []
    for fid, home, away in ((3, 1, 2), (4, 3, 1)):
        ko = f"2026-12-{26 + fid-3}T15:30:00Z"
        official.append(dict(id=fid, event=17, team_h=home, team_a=away, kickoff_time=ko,
                             started=False, finished=False))
        fdr = metrics.fdr_fixture(1.6, 0.9)
        target_rows.append(dict(fixture_id=fid, gameweek=17, home_team_id=home, away_team_id=away,
                                kickoff_time=ko, model_lambda_home=1.6, model_lambda_away=0.9,
                                **{k:fdr[k] for k in ("home_clean_sheet_probability", "away_clean_sheet_probability",
                                                       "overall_fdr_home", "overall_fdr_away")}))
    archive = {
        "source_commit": PROVIDER, "source_snapshot_at": "2026-12-20T05:05:00Z", "next_gameweek": 17,
        "bootstrap": {"events": [{"id": 1, "deadline_time": "2026-08-14T17:30:00Z"},
                                  {"id": 17, "deadline_time": DEADLINE}]},
        "fixtures": official + [{"id": 9, "event": None}],
    }
    return policy, dict(version=1, status="provisional", receipt=receipt, fixtures=target_rows), archive


class FdrEditionTests(unittest.TestCase):
    def setUp(self):
        self.policy, self.plan, self.archive = payloads()

    def pack(self):
        p, i, a = as_json(self.policy), as_json(self.plan), gzip.compress(as_json(self.archive), mtime=0)
        return p, i, a, FdrPins("research/unified-math-v6", "f"*40, "1"*40, "e"*40, PROVIDER,
                               "123", "2", *(sha256(v).hexdigest() for v in (p,i,a)))

    def admit(self, **changes):
        p, i, a, pins = self.pack()
        return open_fdr_rehearsal(p, i, a, pins=pins, **(BASE | changes))

    def test_one_edition_contains_double_gameweek_and_pending(self):
        first = self.admit()
        second = self.admit()
        self.assertEqual(first, second)
        self.assertEqual(tuple(first["fixtures"]), (3, 4))
        self.assertEqual(first["pending_fixture_ids"], (9,))
        self.assertFalse(first["production_enabled"])
        self.assertNotEqual(first["engine_commit"], first["source_forecast_engine_commit"])
        self.assertEqual(first["fixtures"][3]["fdr"], metrics.fdr_fixture(1.6, 0.9))
        with self.assertRaises(TypeError):
            first["fixtures"][3]["fdr"]["overall_fdr_home"] = 5

    def test_blank_horizon_is_not_filled_with_fake_fixtures(self):
        self.assertFalse(any(row["gameweek"] == 18 for row in self.admit()["fixtures"].values()))

    def test_current_policy_refuses_production_and_legacy(self):
        p, _, _, pins = self.pack()
        with self.assertRaisesRegex(EditionError, "not approved"):
            verify_engine_policy(p, pins=pins, purpose="production")
        with self.assertRaisesRegex(EditionError, "legacy archive"):
            verify_engine_policy(p, pins=replace(pins, engine_ref="archive/pre-v6"), purpose="rehearsal")
        self.policy["archive"]["automatic_fallback_allowed"] = True
        with self.assertRaisesRegex(EditionError, "unsafe fallback"):
            self.admit()

    def test_production_requires_all_flags_and_exact_ref_and_commit(self):
        self.policy["target_engine"].update(
            release_status="approved_production", approved_production_ref="main",
            approved_production_engine_commit="f"*40,
        )
        self.policy["activation"].update(production_release_enabled=True, consumer_migration_enabled=True,
                                         runtime_enforcement_installed=True)
        p, _, _, pins = self.pack()
        pins = replace(pins, engine_ref="main")
        verify_engine_policy(p, pins=pins, purpose="production")
        for bad in (replace(pins, engine_ref="feature/elsewhere"), replace(pins, engine_commit="0"*40)):
            with self.assertRaisesRegex(EditionError, "not approved"):
                verify_engine_policy(p, pins=bad, purpose="production")

    def test_bytes_and_receipt_binding(self):
        p, i, a, pins = self.pack()
        for bad_pins in (replace(pins, planning_sha256="2"*64),
                         replace(pins, official_archive_sha256="3"*64),
                         replace(pins, run_attempt="3"),
                         replace(pins, producer_commit="4"*40)):
            with self.subTest(bad_pins=bad_pins), self.assertRaisesRegex(EditionError, "mismatch|Mixed"):
                open_fdr_rehearsal(p, i, a, pins=bad_pins, **BASE)

    def test_stale_future_wrong_gameweek_season_or_deadline_fails(self):
        for change in (dict(now="2026-12-20T04:50:00Z"), dict(now="2026-12-21T00:00:00Z"),
                       dict(now=DEADLINE), dict(season="2025-26"), dict(gameweek=18),
                       dict(deadline="2026-12-26T12:00:00Z"), dict(now="2026-12-20T05:15:00")):
            with self.subTest(change=change), self.assertRaises(EditionError):
                self.admit(**change)

    def test_mixed_schedule_and_malformed_probabilities_fail_even_with_matching_digest(self):
        original = deepcopy(self.plan)
        for field, value in (("fixture_id", 4), ("home_team_id", 2), ("model_lambda_home", 0),
                             ("home_clean_sheet_probability", 0.01), ("overall_fdr_home", True),
                             ("kickoff_time", "2026-12-26T16:00:00Z")):
            self.plan = deepcopy(original)
            self.plan["fixtures"][0][field] = value
            with self.subTest(field=field), self.assertRaises(EditionError):
                self.admit()
        self.plan = original
        self.plan["fixtures"].pop()
        with self.assertRaisesRegex(EditionError, "Missing or additional FDR fixtures"):
            self.admit()
