from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fpl_vortex_core.adapters.day3_analytic_replay import _dc,_sources,audit

NOTEBOOK=Path(__file__).resolve().parents[2]/'legacy_benchmarks/v1/notebooks/DAY3_source.ipynb'


class Day3Analytic(unittest.TestCase):
    def test_pinned_numeric_slice_not_full_notebook(self):
        defs,loop=_sources(NOTEBOOK)
        self.assertNotIn('requests',loop.co_names)
        self.assertNotIn('open',loop.co_names)
        self.assertIn('_vx_phase10_bonus_rank_simulation',defs.co_names)
        self.assertIn('xpts',loop.co_names)
        with TemporaryDirectory() as d:
            p=Path(d)/'changed.ipynb';p.write_bytes(b'{}')
            with self.assertRaisesRegex(ValueError,'unpinned'):_sources(p)

    def test_defcon_minutes_mixture_and_position(self):
        pmf=[(0,.5),(90,.5)]
        self.assertEqual(_dc(10,'GK',pmf),(0.,0.))
        ed,prob=_dc(10,'DEF',pmf)
        self.assertEqual(ed,5.)
        self.assertAlmostEqual(prob,.2710351427640739)
        self.assertEqual(_dc(10,'DEF',pmf,.3),(5.,.3))
        self.assertEqual(_dc(10,'DEF',[(0,1.)]),(0.,0.))

    def test_digest_fail_closed_before_numeric_replay(self):
        with TemporaryDirectory() as d:
            (Path(d)/'manifest.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'digest mismatch'):audit(d,notebook=NOTEBOOK,core_root=d)
