"""Export decisions from one authenticated selected V3 edition without promotion."""
from hashlib import sha256
import json
import re
from math import fsum, isclose
from pathlib import Path

from ..adapters.master_five_week_lineups import evaluate
from ..benchmark.fdr_cycle import canonical, _write_once
from ..master import read


def build(root, bundle, roster, *, expected_sha256, horizon=5):
    doc = read(bundle, expected_sha256=expected_sha256)
    meta = doc["metadata"]
    free_hit = doc["decisions"]["generic_free_hit_draft"]
    budget = round(10 * free_hit["budget"])
    lookahead = evaluate(root, bundle, expected_sha256=expected_sha256, roster=roster,
                         budget_tenths=budget, horizon=horizon)
    squad = {r["id"] for r in free_hit["squad"]}
    first = meta["gameweek"]
    points = {(r["player_id"], r["gameweek"]): r["analytical_xpts"]
              for r in doc["tables"]["player_gameweek"]}
    by_fixture = {}
    for r in doc["tables"]["player_fixture"]:
        if r["player_id"] in squad:
            by_fixture.setdefault((r["player_id"], r["gameweek"]), []).append(r["analytical_xpts"])
    plans, picks = [], []

    def add(scope, gw, gp, xi, bench, cap, vice, expected):
        if (len(xi) != 11 or len(bench) != 4 or set(xi + bench) != squad
                or len(set(xi + bench)) != 15 or cap == vice or not {cap, vice} <= set(xi)):
            raise ValueError("Invalid decision lineup")
        computed = fsum(gp[i] for i in xi) + gp[cap]
        if not isclose(computed, expected, rel_tol=1e-10, abs_tol=1e-9):
            raise ValueError("Decision score and verified forecast differ")
        plans.append(dict(decision=scope, gameweek=gw, captain_id=cap, vice_id=vice,
                          budget_tenths=budget, captain_adjusted_xpts=computed))
        bench_order = {pid: i for i,pid in enumerate(bench, 1)}
        picks.extend(dict(decision=scope, gameweek=gw, player_id=pid, starts=pid in xi,
                          bench_order=bench_order.get(pid), projected_xpts=gp[pid])
                     for pid in sorted(squad))

    add("generic_free_hit_one_week", first, {i: points[i,first] for i in squad},
        [r["id"] for r in free_hit["starting_xi"]], [r["id"] for r in free_hit["bench"]],
        free_hit["captain"]["id"], free_hit["vice_captain"]["id"], free_hit["captain_adjusted_xpts"])
    for w in lookahead["weeks"]:
        gw = w["gameweek"]
        add("fixed_squad_lineup_only", gw, {i: fsum(by_fixture[i,gw]) for i in squad},
            list(w["xi"]), list(w["bench"]), w["captain"], w["vice"], w["xi_plus_captain_xpts"])

    return dict(metadata=dict(schema_version="selected-decision-shadow-v1", season=meta["season"],
                              gameweek=first,target_deadline=meta["target_deadline"],
                              source_edition_sha256=expected_sha256,
                              roster_source_sha256=meta["source_sha256"]["official_schedule"],
                              shared_contract_sha256=meta["shared_contract_sha256"],
                              production_release_enabled=False, model_promotion_allowed=False,
                              scope="authenticated_selected_edition_research_only"),
                plans=plans, picks=picks,
                availability={"generic_free_hit": "verified_one_week",
                              "fixed_squad_lineup": "verified_without_future_transfers_or_chips",
                              "wildcard": "not_generated_from_this_edition",
                              "transfers": "no_authenticated_manager_state",
                              "bench_boost": "no_authenticated_manager_state",
                              "triple_captain": "no_authenticated_manager_state"})


def _schemas(pa, digest, expected_sha256):
    meta = {b"decisions_sha256": digest.encode(), b"source_edition_sha256": expected_sha256.encode(),
            b"scope": b"selected_edition_research_only"}
    columns = (
        ("plans", [("decision", pa.string()), ("gameweek", pa.int64()), ("captain_id", pa.int64()),
                   ("vice_id", pa.int64()), ("budget_tenths", pa.int64()), ("captain_adjusted_xpts", pa.float64())]),
        ("picks", [("decision", pa.string()), ("gameweek", pa.int64()), ("player_id", pa.int64()),
                   ("starts", pa.bool_()), ("bench_order", pa.int64()), ("projected_xpts", pa.float64())]),
    )
    return {table: pa.schema(structure, metadata=meta) for table, structure in columns}


def read_tables(folder, *, expected_decision_sha256, expected_source_sha256):
    """Read only the requested immutable decision edition; reject corrupt files."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    folder = Path(folder)
    if (folder.is_symlink() or any(not isinstance(d, str) or not re.fullmatch(r"[0-9a-f]{64}", d)
                                  for d in (expected_decision_sha256, expected_source_sha256))):
        raise ValueError("Unsafe decision source identity")

    def member(name):
        filename = folder / name
        if filename.is_symlink() or not filename.is_file():
            raise ValueError(f"Missing or unsafe decision member: {name}")
        return filename.read_bytes()

    raw = member("decisions.json")
    if sha256(raw).hexdigest() != expected_decision_sha256:
        raise ValueError("Decision JSON digest mismatch")
    doc = json.loads(raw)
    receipt = json.loads(member("receipt.json"))
    metadata = doc["metadata"]
    if (metadata["source_edition_sha256"] != expected_source_sha256
            or metadata["schema_version"] != "selected-decision-shadow-v1"
            or metadata["production_release_enabled"] is not False
            or metadata["model_promotion_allowed"] is not False
            or receipt.pop("decision_sha256") != expected_decision_sha256):
        raise ValueError("Wrong decision edition or scope")
    tables = receipt.pop("tables")
    if receipt != metadata or set(tables) != {"plans", "picks"}:
        raise ValueError("Decision receipt does not match JSON metadata")
    for name, schema in _schemas(pa, expected_decision_sha256, expected_source_sha256).items():
        binary = member(name + ".parquet")
        spec = tables[name]
        if (sha256(binary).hexdigest() != spec["sha256"] or type(spec["rows"]) is not int
                or spec["rows"] != len(doc[name])):
            raise ValueError("Selected decision Parquet digest or row count mismatch")
        with pq.ParquetFile(pa.BufferReader(binary)) as reader:
            loaded = reader.read(use_threads=False)
        if loaded.to_pylist() != doc[name] or not loaded.schema.equals(schema, check_metadata=True):
            raise ValueError("Selected decision Parquet verification failed")
    return doc


def export(root, bundle, roster, output, *, expected_sha256, horizon=5):
    import pyarrow as pa
    import pyarrow.parquet as pq

    doc = build(root, bundle, roster, expected_sha256=expected_sha256, horizon=horizon)
    raw = canonical(doc)
    digest = sha256(raw).hexdigest()
    folder = Path(output) / digest
    _write_once(folder / "decisions.json", raw)
    tables = {}
    for table, schema in _schemas(pa, digest, expected_sha256).items():
        sink = pa.BufferOutputStream()
        pq.write_table(pa.Table.from_pylist(doc[table], schema=schema), sink, compression="zstd")
        binary = sink.getvalue().to_pybytes()
        filename = folder / (table + ".parquet")
        _write_once(filename, binary)
        tables[table] = {"rows": len(doc[table]), "sha256": sha256(binary).hexdigest()}
    receipt = dict(**doc["metadata"], decision_sha256=digest, tables=tables)
    _write_once(folder / "receipt.json", canonical(receipt) + b"\n")
    if read_tables(folder, expected_decision_sha256=digest, expected_source_sha256=expected_sha256) != doc:
        raise ValueError("Selected decision JSON read-back differed")
    return receipt


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "bundle", "roster", "output"):
        parser.add_argument("--" + key, type=Path, required=key != "root", default=Path(".") if key == "root" else None)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--horizon", type=int, default=5)
    opts = parser.parse_args()
    print(json.dumps(export(opts.root, opts.bundle, opts.roster, opts.output,
                            expected_sha256=opts.sha256, horizon=opts.horizon), indent=2))


if __name__ == "__main__":
    main()
