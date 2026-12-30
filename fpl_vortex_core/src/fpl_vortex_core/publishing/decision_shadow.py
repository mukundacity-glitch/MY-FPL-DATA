"""One-round WC/FH research squad and incumbent XI, without a personal chip recommendation."""

import gzip
import json
from hashlib import sha256
from pathlib import Path

from ..adapters.original_wcfh_plan import PIN, evaluate_static_squad
from ..adapters.wcfh_research import run_fixture_squad
from ..benchmark.fdr_cycle import _write_once, canonical
from ..contracts.shared_bundle import shared_manifest


def build_decision(root, archive, *, expected_sha256):
    """Run the archived benchmark acquisition and the original notebook's XI scoring."""
    result = run_fixture_squad(root, archive, expected_sha256=expected_sha256)
    raw = Path(archive).read_bytes()
    if sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("Decision forecast source changed")
    source = json.loads(gzip.decompress(raw))
    gw = result["gameweek"]
    draft = result["selected"]
    forecasts = [
        dict(gameweek=gw, player_id=row["id"], gameweek_expected_points=row["weekly_points"][gw])
        for row in draft
    ]
    stage = evaluate_static_squad(root, [
        dict(player_id=p["id"], team_id=p["club_id"], position=p["position"], price_tenths=p["price_tenths"])
        for p in draft
    ], (gw,), forecasts, budget_tenths=result["budget_tenths"])[0]
    status = "shadow_research_squad_only"
    header = dict(schema_version="decision-shadow-v1", season=source["model"]["season"].replace("/", "-"),
                  gameweek=gw, target_deadline=source["model"]["deadlineAt"],
                  model_computed_at=source["model"]["computedAt"], data_cutoff=source["source_snapshot_at"],
                  source_sha256=expected_sha256, incumbent_lineup_notebook_sha256=PIN,
                  shared_contract_sha256=shared_manifest(root)["contract_sha256"], status=status,
                  scope="one_round", acquisition_model="archived_benchmark_milp",
                  budget_tenths=result["budget_tenths"], cost_tenths=result["cost_tenths"],
                  formation=stage["formation"], captain=stage["captain"], vice=stage["vice"],
                  xi_xpts=stage["xi_xpts"], xi_plus_captain_xpts=stage["xi_plus_captain_xpts"],
                  transfer_plan=None, chip_recommendation=None, production_release_enabled=False)
    bench = {player: rank for rank, player in enumerate(stage["bench"], 1)}
    rows = [dict(gameweek=gw, player_id=row["id"], team_id=row["club_id"], position=row["position"],
                 price_tenths=row["price_tenths"], xpts=float(row["weekly_points"][gw]),
                 starts=row["id"] in stage["xi"], bench_order=bench.get(row["id"]),
                 captain=row["id"] == stage["captain"], vice=row["id"] == stage["vice"])
            for row in sorted(draft, key=lambda p: p["id"])]
    return dict(metadata=header, squad=rows)


def export_decision(root, archive, output, *, expected_sha256):
    import pyarrow as pa
    import pyarrow.parquet as pq

    doc = build_decision(root, archive, expected_sha256=expected_sha256)
    body = canonical(doc)
    uid = sha256(body).hexdigest()
    schema = pa.schema([(k, pa.int64()) for k in ("gameweek", "player_id", "team_id", "price_tenths", "bench_order")]
                       + [("position", pa.string()), ("xpts", pa.float64())]
                       + [(k, pa.bool_()) for k in ("starts", "captain", "vice")],
                       metadata={b"canonical_json_sha256": uid.encode(), b"scope": b"shadow_only"})
    table = pa.Table.from_pylist(doc["squad"], schema=schema)
    sink = pa.BufferOutputStream()
    pq.write_table(table, sink, compression="zstd")
    encoded = sink.getvalue().to_pybytes()
    folder = Path(output)/uid
    _write_once(folder/"decision.json", body)
    _write_once(folder/"squad.parquet", encoded)
    loaded = (folder/"decision.json").read_bytes()
    reader = pq.ParquetFile(folder/"squad.parquet")
    try:
        if loaded != body or not reader.read(use_threads=False).equals(table, check_metadata=True):
            raise ValueError("Shadow decision export did not round-trip")
    finally:
        reader.close()
    _write_once(folder/"receipt.json", canonical(dict(json_sha256=uid, rows=len(doc["squad"]),
                parquet_sha256=sha256(encoded).hexdigest(), production_release_enabled=False)))
    return folder


if __name__ == "__main__":
    import argparse
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."))
    cli.add_argument("--source", type=Path, required=True)
    cli.add_argument("--source-sha256", required=True)
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    print(export_decision(args.root, args.source, args.output, expected_sha256=args.source_sha256))
