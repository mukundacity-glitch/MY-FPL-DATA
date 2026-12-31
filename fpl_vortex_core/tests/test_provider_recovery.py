import unittest
from unittest.mock import Mock
from fpl_vortex_core.ingestion.provider_history import ProviderLedgerPending, pending_history, require_ledger
from fpl_vortex_core.publishing.provider_recovery import collect_training_inputs


def source(deferred=None):
    return {"target_gw":19,"deadline":"2027-01-01T18:30:00Z","cutoff":"2026-12-31T13:00:00Z",
            "day3_bps":{"season":"2026-27"},"history_gws":list(range(1,18 if deferred else 19)),
            "excluded_history_gameweeks":[18] if deferred else [],"rows":[],
            "settled_fixtures":[]}


class RecoveryTests(unittest.TestCase):
    def test_real_failure_shape_is_recoverable_only_for_latest_gameweek(self):
        with self.assertRaises(ProviderLedgerPending) as c:
            require_ledger(18,"26-27-prem-fulham-vs-arsenal",0,0,0)
        self.assertEqual(c.exception.missing,("player_match","shots"))
        capture=Mock(side_effect=[source(),source(18)])
        compute=Mock(side_effect=[c.exception,({},{"verified":True})])
        src,obs=collect_training_inputs("provider",capture=capture,compute=compute)
        self.assertEqual(capture.call_count,2)
        self.assertEqual(capture.call_args.kwargs["provider_pending_gameweek"],18)
        self.assertEqual(compute.call_args.kwargs["settled_gameweeks"],list(range(1,18)))
        self.assertEqual(src["provider_history_pending"]["gameweek"],18)
        self.assertEqual(src["provider_history_pending"]["missing"],["player_match","shots"])
        self.assertTrue(obs["verified"])

    def test_complete_provider_automatically_restores_full_history(self):
        capture=Mock(return_value=source())
        compute=Mock(return_value=({},{"verified":True}))
        src,_=collect_training_inputs("provider",capture=capture,compute=compute)
        self.assertEqual(capture.call_count,1)
        self.assertEqual(src["history_gws"],list(range(1,19)))
        self.assertNotIn("provider_history_pending",src)
        require_ledger(18,"complete",22,22,13)

    def test_older_gap_or_identity_mismatch_is_never_downgraded(self):
        for error in (ProviderLedgerPending(17,"older",["shots"]),ValueError("identity mismatch")):
            capture=Mock(return_value=source())
            with self.assertRaises(ValueError):
                collect_training_inputs("provider",capture=capture,compute=Mock(side_effect=error))
            self.assertEqual(capture.call_count,1)
        with self.assertRaisesRegex(ValueError,"identities") as failure:
            require_ledger(18,"unmapped",22,0,15)
        self.assertNotIsInstance(failure.exception,ProviderLedgerPending)

    def test_no_second_deferral_or_target_shift(self):
        capture=Mock(side_effect=[source(),source(18)])
        compute=Mock(side_effect=[ProviderLedgerPending(18,"last",["shots"]),
                                   ProviderLedgerPending(17,"older",["shots"])])
        with self.assertRaises(ProviderLedgerPending):
            collect_training_inputs("provider",capture=capture,compute=compute)
        self.assertEqual(capture.call_count,2)
        changed=source(18)
        changed["target_gw"]=20
        with self.assertRaisesRegex(ValueError,"Official history changed"):
            collect_training_inputs("provider",capture=Mock(side_effect=[source(),changed]),
                compute=Mock(side_effect=ProviderLedgerPending(18,"last",["shots"])))

    def test_pending_policy_keeps_existing_official_behavior(self):
        self.assertEqual(pending_history(range(1,18),{18},19,None),{18})
        self.assertEqual(pending_history(range(1,19),set(),19,18),{18})
        for history, official, target, defer in ((range(1,18),set(),19,18),
                (range(1,19),{17},19,18),(range(1,19),set(),19,17),
                (range(1,2),set(),2,1)):
            with self.assertRaises(ValueError):
                pending_history(history,official,target,defer)
