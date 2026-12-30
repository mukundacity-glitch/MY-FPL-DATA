"""Prove selected engine source equals the original approved numerical closure."""
import ast
from hashlib import sha256
import json
from pathlib import Path
import unittest

from fpl_vortex_core.selected_math_source import source_text
from fpl_vortex_core.adapters import original_shared_return_replay as shared
from fpl_vortex_core.adapters import day3_analytic_replay as analytic
from fpl_vortex_core.adapters import original_wcfh_plan as plan
from fpl_vortex_core.adapters import original_freehit_acquisition as freehit
from fpl_vortex_core.adapters import original_wildcard_acquisition as wildcard

ROOT = Path(__file__).resolve().parents[2]
FEATURES = {"_vx_phase10_"+n for n in (
    "weighted_rate", "position_code", "build_assist_calibration", "availability",
    "set_piece_role", "weighted_mean", "shrunk_rate", "recent_gw",
    "short_rest_multipliers", "player_features", "summarize_defcon")}
SCORERS = {"_vx_phase10_"+n for n in (
    "expected_floor_poisson", "prob_ge_poisson", "apply_fixture_minutes",
    "bonus_rank_simulation", "competition_bonus_awards")}
CONSTANTS = {"PHASE10_"+n for n in (
    "CLEAN_SHEET_MIN_MINUTES","BPS_RULES","BPS_SIGMA_FLOOR","BONUS_SEED",
    "BONUS_SIMULATIONS","ATTACK_ALLOCATION_MODEL","ASSIST_MODEL",
    "CLEAN_SHEET_JOINT_MODEL","DEFENSIVE_STATE_MODEL")}

def cell(path, pin, idx):
    raw = path.read_bytes()
    if sha256(raw).hexdigest()!=pin:
        raise ValueError("Original source identity changed")
    return ast.parse("".join(json.loads(raw)["cells"][idx]["source"])).body

def dump(nodes):
    return [ast.dump(n, include_attributes=False) for n in nodes]

def selected_player(nodes):
    result = []
    for n in nodes:
        if isinstance(n,ast.FunctionDef) and n.name in shared.FUNCS|FEATURES|SCORERS:
            result.append(n)
        elif isinstance(n,ast.Assign) and len(n.targets)==1 and getattr(n.targets[0],"id",None) in shared.ASSIGNS|CONSTANTS:
            result.append(n)
        elif isinstance(n,ast.For) and n.lineno==2077 and n.end_lineno==2413:
            result.append(n)
    return result

def selected_modules(nodes):
    return [n for n in nodes if isinstance(n, ast.Expr)
            and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Attribute)
            and n.value.func.attr=="write_text"
            and isinstance(n.value.func.value,ast.BinOp)
            and getattr(n.value.func.value.right,"value",None) in ("gameweek_plan.py","free_hit_plan.py")]

def embedded_optimizer(nodes):
    fn=next(n for n in nodes if isinstance(n,ast.FunctionDef) and n.name=="_vx_sync_saved_wildcard_optimizer")
    return next(n for n in fn.body if isinstance(n,ast.Assign)
                and getattr(n.targets[0],"id",None)=="compressed_b64")

class SelectedMathSourceTests(unittest.TestCase):
    def test_player_source_exact_numerical_closure(self):
        original=cell(ROOT/"legacy_benchmarks/v1/notebooks/DAY3_source.ipynb",shared.NOTEBOOK_SHA,18)
        actual=ast.parse(source_text("player")).body
        self.assertEqual(dump(actual),dump(selected_player(original)))
        self.assertEqual(len(actual),47)
        self.assertEqual(set(shared._kernel(None)),set(shared._kernel(ROOT/"legacy_benchmarks/v1/notebooks/DAY3_source.ipynb")))
        analytic._sources(None)

    def test_freehit_sources_exact(self):
        original=cell(ROOT/plan.PATH,plan.PIN,4)
        actual=ast.parse(source_text("free_hit")).body
        self.assertEqual(dump(actual),dump(selected_modules(original)))
        self.assertEqual(len(actual),2)
        self.assertEqual(set(vars(freehit._load(None))),set(vars(freehit._load(ROOT))))

    def test_squad_sources_exact(self):
        original=cell(ROOT/plan.PATH,plan.PIN,14)
        actual=ast.parse(source_text("squad")).body
        names={"_vx_best_lineup_local","vx_static_plan_score"}
        self.assertEqual(dump([n for n in actual if getattr(n,"name",None) in names]),
                         dump([n for n in original if getattr(n,"name",None) in names]))
        self.assertEqual(dump([embedded_optimizer(actual)]),dump([embedded_optimizer(original)]))
        self.assertEqual(len(actual),3)
        self.assertTrue(callable(plan._load(None)))
        for variable in (False,True):
            self.assertTrue(callable(wildcard._original(None,variable_horizon=variable)))
