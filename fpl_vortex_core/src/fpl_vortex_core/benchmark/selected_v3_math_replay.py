"""Run the selected V3 numeric chain on one authenticated prepared edition.

No live feature collection, full notebook execution, media, prediction release
or model selection. Passing math cannot certify a newer upstream capture.
"""
from collections import defaultdict
from hashlib import sha256
from math import fsum, isclose, isfinite
from pathlib import Path

from ..adapters.original_shared_return_replay import GW15_HASHES, audit, load_gw15_roles
from ..master import read, export
from .fdr_cycle import canonical, _write_once

RETURN_FIELDS = ("return_mc_mean","return_mc_std","return_p10","return_p25","return_p50",
                 "return_p75","return_p90","prob_10_plus","prob_15_plus")


def _stats_match(reference, computed):
    return (set(computed)==set(RETURN_FIELDS)
            and all(isinstance(computed[k],(int,float)) and not isinstance(computed[k],bool)
                    and isfinite(computed[k])
                    and isclose(reference[k],computed[k],abs_tol=5e-9,rel_tol=1e-9)
                    for k in RETURN_FIELDS))


def validate_recomputed_returns(tables, formula_rows):
    """Match all fixture rows and each single-fixture target weekly distribution.

    A sum of independent percentiles is not a model of multi-fixture returns.
    This verifier deliberately does not infer a distribution for a double week
    or for a multigameweek horizon.
    """
    fixture=tables["player_fixture"]
    keyed={(r["player_id"],r["fixture_id"]):r for r in fixture}
    if (not keyed or len(keyed)!=len(fixture) or set(keyed)!=set(formula_rows)):
        raise ValueError("Recomputed returns do not cover the selected fixture edition")
    values=[]
    for key in sorted(keyed):
        current=formula_rows[key]
        if not _stats_match(keyed[key],current):
            raise ValueError("Recomputed player fixture returns differ from the selected edition")
        values.append(dict(player_id=key[0],fixture_id=key[1],**{k:float(current[k]) for k in RETURN_FIELDS}))
    by_week=defaultdict(list)
    for r in fixture:
        by_week[(r["player_id"],r["gameweek"])].append(r)
    weekly=tables["player_gameweek"]
    if not weekly or len({(r["player_id"],r["gameweek"]) for r in weekly})!=len(weekly):
        raise ValueError("Missing or repeated selected weekly forecast identities")
    counts={"weekly_distribution_rows_recomputed":0,"weekly_distribution_rows_not_recomputed":0}
    for week in weekly:
        parts=by_week[week["player_id"],week["gameweek"]]
        if not parts or len(parts)!=week["fixture_count"]:
            raise ValueError("Missing or duplicated weekly fixture inputs")
        if not isclose(week["analytical_xpts"],fsum(x["analytical_xpts"] for x in parts),abs_tol=1e-8,rel_tol=1e-9):
            raise ValueError("Incorrect selected weekly analytical sum")
        if len(parts)!=1:
            counts["weekly_distribution_rows_not_recomputed"]+=1
            continue
        key=(parts[0]["player_id"],parts[0]["fixture_id"])
        if not _stats_match(week,formula_rows[key]):
            raise ValueError("Single-fixture weekly return distribution changed")
        counts["weekly_distribution_rows_recomputed"]+=1
    return dict(**counts,fixture_distribution_rows_recomputed=len(values),
                fixture_distribution_sha256=sha256(canonical(values)).hexdigest(),
                multiweek_quantiles_verified=False)


def validate_analytical_scores(table, scores):
    expected = {(r["player_id"],r["fixture_id"]):r["analytical_xpts"] for r in table}
    if not expected or len(expected)!=len(table) or set(expected)!=set(scores):
        raise ValueError("Recomputed analytical xPts do not cover the selected fixtures")
    if not all(isfinite(scores[k]) and isclose(scores[k],value,abs_tol=5e-9,rel_tol=1e-9)
               for k,value in expected.items()):
        raise ValueError("Recomputed analytical xPts differ from the selected edition")
    rows = [(p,f,float(scores[p,f])) for p,f in sorted(scores)]
    return dict(analytical_fixture_rows=len(rows),analytical_xpts_sha256=sha256(canonical(rows)).hexdigest())


def run(root, source, pins, roster_schedule, *, roles_root, output):
    """Build, independently recompute, and verify the existing Dec 8 V3 edition."""
    root,source,output=map(Path,(root,source,output))
    if any(pins.get(name)!=digest for name,digest in GW15_HASHES.items() if name!="phase10_player_features"):
        raise ValueError("This numeric replay is only supported for the independently pinned Dec 8 edition")
    bundle=export(root,source,pins,roster_schedule,output/"master")
    edition=read(bundle,expected_sha256=bundle.name)
    metadata=edition["metadata"]
    if metadata["prepared_team_inputs"]["status"]!="prepared_inputs_replayed":
        raise ValueError("Complete prepared team sources are needed for a chained V3 replay")
    rows={}
    def observe(pid,fid,result):
        if (pid,fid) in rows:
            raise ValueError("Duplicate recomputed fixture result")
        rows[pid,fid]=result

    result=audit(source,notebook=root/"legacy_benchmarks/v1/notebooks/DAY3_source.ipynb",
                 file_hashes=GW15_HASHES,role=load_gw15_roles(roles_root),observe=observe)
    if (result["snapshot_id"]!=metadata["snapshot_id"] or result["mismatch_rows"]
            or result["excluded_missing_role_rows"]):
        raise ValueError("Original numeric replay could not verify every fixture")
    comparison=validate_recomputed_returns(edition["tables"],rows)
    from ..adapters.day3_analytic_replay import audit as audit_analytical

    points={}
    def observe_points(fid,pid,points_value):
        if (pid,fid) in points:
            raise ValueError("Duplicate recomputed analytical score")
        points[pid,fid]=points_value

    analytical=audit_analytical(source,notebook=root/"legacy_benchmarks/v1/notebooks/DAY3_source.ipynb",
                                core_root=roles_root,observer=observe_points)
    if analytical["snapshot_id"]!=metadata["snapshot_id"] or analytical["outcome"]!="MATCH" or analytical["mismatch_fields"]:
        raise ValueError("Original analytical replay did not match the selected archive edition")
    analytical_comparison=validate_analytical_scores(edition["tables"]["player_fixture"],points)
    decisions=edition["decisions"]["generic_free_hit_draft"]
    receipt=dict(scope="recomputed_original_selected_math_from_authenticated_prepared_edition",
                 live_upstream_generation_verified=False,historical_eligibility_verified=False,
                 production_release_enabled=False,selected_edition_sha256=bundle.name,
                 target_gameweek=metadata["gameweek"],target_deadline=metadata["target_deadline"],
                 source_hashes=metadata["source_sha256"],prepared_team_context=metadata["prepared_team_inputs"],
                 team_fixture_sides=len(edition["tables"]["team_fixture"]),
                 original_fixture_return_replay=result,weekly_and_fixture_comparison=comparison,
                 original_analytical_replay=analytical,analytical_comparison=analytical_comparison,
                 generic_free_hit= {k:decisions[k] for k in ("total_cost","captain_adjusted_xpts","formation")})
    ident=sha256(canonical(receipt)).hexdigest()
    _write_once(output/"receipts"/(ident+".json"),canonical(receipt)+b"\n")
    return receipt


if __name__=="__main__":
    import argparse,json
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root",type=Path,default=Path("."))
    cli.add_argument("--source",type=Path,required=True)
    cli.add_argument("--pins",type=Path,required=True)
    cli.add_argument("--roster",type=Path,required=True)
    cli.add_argument("--roles",type=Path,required=True)
    cli.add_argument("--output",type=Path,required=True)
    a=cli.parse_args()
    print(json.dumps(run(a.root,a.source,json.loads(a.pins.read_bytes()),a.roster,roles_root=a.roles,output=a.output),
                     indent=2,allow_nan=False))
