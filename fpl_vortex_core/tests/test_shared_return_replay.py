import tempfile
from pathlib import Path
from unittest import TestCase
from fpl_vortex_core.adapters.original_shared_return_replay import _kernel, support_independent


class TestSharedV3Replay(TestCase):
    def test_pinned_kernel_no_ui_or_io(self):
        n=_kernel(Path(__file__).resolve().parents[2]/"legacy_benchmarks/v1/notebooks/DAY3_source.ipynb")
        self.assertEqual(n["PHASE10_RETURN_SIMULATIONS"],1600)
        self.assertEqual(n["PHASE10_RETURN_MODEL"],"SHARED_GOAL_CLOCK_COPULA_MONTE_CARLO_V3")
        self.assertNotIn("_vx_phase10_load_core_evidence",n)
        self.assertNotIn("PHASE10_READY",n)

    def test_tampered_notebook_rejected_before_execution(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"source"
            p.write_text("raise RuntimeError()")
            with self.assertRaisesRegex(ValueError,"Unrecognized math source"):
                _kernel(p)

    def test_role_omission_is_not_an_empty_history_default(self):
        self.assertFalse(support_independent(.9,.55,53))
        self.assertTrue(support_independent(1,1,82))
        self.assertTrue(support_independent(.8,0,30))
        self.assertTrue(support_independent(.9,.5,70))

    def test_missing_role_blob_archive_fails_closed(self):
        from fpl_vortex_core.adapters.original_shared_return_replay import load_gw15_roles
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(ValueError,"Incomplete or corrupted"):
                load_gw15_roles(td)
