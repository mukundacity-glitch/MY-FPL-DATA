import json
from pathlib import Path
import tempfile
import unittest
from fpl_vortex_core.adapters.official_baseline import OfficialBaseline
from fpl_vortex_core.benchmark.walk_forward import walk_forward
import test_official_baseline as baseline_tests


class FoldTargetTests(unittest.TestCase):
    def test_old_round_cannot_be_reused(self):
        fixture = baseline_tests.BaselineTests()
        fixture.setUp()
        fixture.sign()
        settled = []
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "gw14.json").write_text(json.dumps(fixture.evidence))
            with self.assertRaisesRegex(ValueError, "different benchmark deadline"):
                walk_forward(["2026-12-12T11:00:00Z"], root, [OfficialBaseline], settled.append)
        self.assertEqual(settled, [])

    def test_equivalent_deadline_is_admitted(self):
        fixture = baseline_tests.BaselineTests()
        fixture.setUp()
        fixture.sign()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "gw14.json").write_text(json.dumps(fixture.evidence))
            rows = walk_forward(["2026-12-05T06:00:00-05:00"], root, [OfficialBaseline], lambda _: [])
        self.assertEqual(rows[0]["predictions"]["official_baseline"][1]["xpts"], 3.2)
