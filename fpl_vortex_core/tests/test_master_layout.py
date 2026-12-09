import unittest

from fpl_vortex_core import benchmarking, decision_engine, optimization, player_math, team_math, validation
from fpl_vortex_core.adapters import original_day1, original_freehit_acquisition, original_wildcard_acquisition
from fpl_vortex_core.benchmark import promotion
from fpl_vortex_core.contracts import fpl_scoring
from fpl_vortex_core import master


class MasterLayout(unittest.TestCase):
    def test_new_namespaces_reuse_existing_implementations(self):
        self.assertIs(player_math.project_day1_fixture, original_day1.fixture_projection)
        self.assertIs(decision_engine.score_manager_picks, fpl_scoring.score_manager_picks)
        self.assertIs(optimization.run_freehit, original_freehit_acquisition.run_freehit)
        self.assertIs(optimization.run_wildcard, original_wildcard_acquisition.run_wildcard)
        self.assertEqual(optimization.MAX_WILDCARD_GAMEWEEKS, 10)
        self.assertIs(benchmarking.player_gate, promotion.player_gate)
        self.assertIs(team_math.verify_selected_team_edition, master.normalize_team_sources)
        self.assertIs(validation.read_verified_master, master.read)
