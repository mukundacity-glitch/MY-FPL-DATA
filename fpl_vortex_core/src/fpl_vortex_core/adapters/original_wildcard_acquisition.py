"""Six-GW MILP from the pinned notebook's embedded Wildcard optimizer, shadow only.

Call only with individually prepared original-model rows. No extrapolation, network,
notebook setup, rendering, publication or fallback optimizer.
"""
import ast
import base64
import copy
import gzip
from hashlib import sha256
import json
import math
from collections import Counter
from pathlib import Path

from .original_wcfh_plan import PATH, PIN

OPTIMIZER_SHA = "10969b65f5ca8aa91a384b508430db047b5df0c757182961287c66afeed9622f"
NEEDED = {"num","prepare_pool","build_wildcard_squad","formation","weekly_plans","validate","build_bench_boost_path"}


def _original(root):
    import numpy as np
    from scipy.optimize import milp, Bounds, LinearConstraint
    from scipy.sparse import lil_matrix
    notebook = (Path(root) / PATH).read_bytes()
    if sha256(notebook).hexdigest() != PIN:
        raise ValueError("WC-FH notebook source changed")
    cell = ast.parse("".join(json.loads(notebook)["cells"][14]["source"]))
    wrapper = next(x for x in cell.body if getattr(x,"name","") == "_vx_sync_saved_wildcard_optimizer")
    encoded = next(ast.literal_eval(a.value) for a in wrapper.body if isinstance(a,ast.Assign)
                   and getattr(a.targets[0],"id","") == "compressed_b64")
    raw = gzip.decompress(base64.b64decode(encoded, validate=True))
    if sha256(raw).hexdigest() != OPTIMIZER_SHA:
        raise ValueError("WC-FH embedded solver source changed")
    tree = ast.parse(raw.decode())
    selected = [x for x in tree.body if isinstance(x, ast.FunctionDef) and x.name in NEEDED]
    ns = dict(np=np,milp=milp,Bounds=Bounds,LinearConstraint=LinearConstraint,lil_matrix=lil_matrix,
              math=math,copy=copy,Counter=Counter)
    for st in tree.body:
        if isinstance(st,ast.Assign) and len(st.targets)==1 and getattr(st.targets[0],"id","") in {"COUNTS","POSITIONS"}:
            ns[st.targets[0].id] = ast.literal_eval(st.value)
    if len(selected) != len(NEEDED) or not {"COUNTS","POSITIONS"} <= set(ns):
        raise ValueError("Original solver closure incomplete")
    exec(compile(ast.Module(body=selected,type_ignores=[]),PATH + ":embedded-wildcard", "exec"),ns)
    return ns["build_wildcard_squad"]


def run_wildcard(root, players, teams, fixtures, weeks, *, budget_tenths, models, weekly_models,
                 completed_gameweeks, solver_seconds=45, bench_boost="Unknown"):
    weeks=list(weeks)
    if (len(weeks)!=6 or any(type(g) is not int or not 1<=g<=38 for g in weeks)
            or weeks!=list(range(weeks[0],weeks[0]+6))):
        raise ValueError("Need six consecutive gameweeks for this original optimizer")
    if (type(budget_tenths) is not int or budget_tenths<=0 or type(completed_gameweeks) is not int
            or not 0<=completed_gameweeks<weeks[0] or type(solver_seconds) is not int or not 1<=solver_seconds<=120
            or bench_boost not in {"Available","Used","Unknown"}):
        raise ValueError("Invalid Wildcard budget, solver time, chip or completed-gameweek state")
    def ids(rows,key):
        values=[row[key] for row in rows]
        if any(type(k)is not int or k<1 for k in values) or len(set(values))!=len(values):
            raise ValueError("Duplicate or invalid Wildcard identity")
        return set(values)
    pids=ids(players,"id"); tids=ids(teams,"id")
    if (any(p["team"] not in tids for p in players) or not ids(models,"player_id")<=pids):
        raise ValueError("Unknown Wildcard club or player")
    seen=set()
    for row in weekly_models:
        key=(row["player_id"],row["gameweek"])
        if (any(type(x)is not int for x in key) or key[0] not in pids or key[1] not in weeks or key in seen):
            raise ValueError("Invalid/duplicate weekly model input")
        seen.add(key)
    # Reject arbitrary horizon extrapolation, not genuine original unprojected reserves:
    # no candidate's point estimate is silently projected into an absent gameweek.
    if {g for _,g in seen} != set(weeks):
        raise ValueError("Missing original weekly model inputs")
    return _original(root)(players,teams,fixtures,weeks[0],budget=budget_tenths/10,
                           context=dict(available_gameweeks=weeks,currency_multiplier=10,
                                        models=models,weekly_models=weekly_models,completed_gameweeks=completed_gameweeks,
                                        solver_seconds=solver_seconds,bench_boost=bench_boost))
