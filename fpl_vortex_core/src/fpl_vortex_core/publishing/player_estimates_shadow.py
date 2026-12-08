"""Publish mean-only xPts from the original website kernel, as a private shadow sidecar."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path

from ..adapters.original_website import OriginalWebsitePlayer, _COUNT_FIELDS, _RATE_FIELDS
from ..benchmark.fdr_cycle import _write_once, canonical
from ..contracts.shared_bundle import shared_manifest
from ..ingestion.official_team_feed import fetch
from ..ingestion.point_in_time import instant


def _only(raw, keys):
    return {key: raw[key] for key in keys}


def build_player_estimates(root, output, *, load=fetch):
    """One coherent official read; input is filtered to model-required public fields."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    b,b_observed,b_source=load("bootstrap-static/")
    f,f_observed,f_source=load("fixtures/")
    now=max(b_observed,f_observed)
    earliest=min(b_source,f_source)
    if (earliest > now or now-earliest > timedelta(minutes=30)
            or abs(b_observed-f_observed)>timedelta(minutes=4)):
        raise ValueError("Stale or inconsistent player forecast source clocks")
    boot, fixtures = json.loads(b), json.loads(f)
    target = [row for row in boot["events"] if row["is_next"] is True]
    if len(target) != 1:
        raise ValueError("Need exactly one upcoming gameweek for player forecasts")
    gw=target[0]["id"]
    deadline=instant(target[0]["deadline_time"])
    active=[instant(row["deadline_time"]) for row in boot["events"] if instant(row["deadline_time"])>now]
    if not active or deadline != min(active):
        raise ValueError("The selected FPL deadline is not the earliest upcoming deadline")
    player_keys=set(_COUNT_FIELDS)|set(_RATE_FIELDS)|{"id","element_type","team","status","chance_of_playing_next_round","own_goals",
        "penalties_saved","penalties_missed","ep_next"}
    team_keys={"id","short_name","strength","strength_overall_home","strength_overall_away",
               "strength_attack_home","strength_attack_away","strength_defence_home","strength_defence_away"}
    fixture_keys={"id","event","team_h","team_a","team_h_difficulty","team_a_difficulty","finished","started"}
    selected_fixtures=[_only(r,fixture_keys) for r in fixtures if r["event"] == gw]
    if not selected_fixtures or any(r["finished"] is not False or r["started"] is not False for r in selected_fixtures):
        raise ValueError("Player forecast fixtures are missing or have already started")
    payload=dict(target_gameweek=gw,target_deadline=deadline.isoformat(),
                 completed_events=sum(e["finished"] is True and e["data_checked"] is True for e in boot["events"]),
                 players=[_only(r,player_keys) for r in boot["elements"]],
                 teams=[_only(r,team_keys) for r in boot["teams"]], fixtures=selected_fixtures)
    raw=json.dumps(payload,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    evidence={"payload":payload,"sha256":sha256(raw).hexdigest(),"evidence_class":"point_in_time",
              "observed_at":now.isoformat(),"effective_at":earliest.isoformat()}
    model=OriginalWebsitePlayer(root)
    projections=model.predict(evidence)
    indexed = {x["id"]:x for x in payload["players"]}
    for row in projections:
        p = indexed[row["player_id"]]
        advertised = p["ep_next"]
        if advertised is None or advertised == "":
            advertised = None
        else:
            advertised = float(advertised)
            if not isfinite(advertised):
                raise ValueError("Non-finite official ep_next")
        row["official_ep_next"] = advertised
        row["position"] = ("GK","DEF","MID","FWD")[p["element_type"]-1]
    made=datetime.now(timezone.utc)
    if not now <= made < deadline:
        raise ValueError("Player estimates did not complete before the deadline")
    shared=shared_manifest(root)["contract_sha256"]
    first_year=instant(next(r for r in boot["events"] if r["id"]==1)["deadline_time"]).year
    metadata={"model":model.model_id,"observed_at":now.isoformat(),"generated_at":made.isoformat(),
              "season":f"{first_year}-{(first_year+1)%100:02}","input_sha256":evidence["sha256"],
              "provider_bootstrap_sha256":sha256(b).hexdigest(),"provider_fixtures_sha256":sha256(f).hexdigest(),
              "shared_contract_sha256":shared,"gameweek":gw,"target_deadline":deadline.isoformat(),
              "availability":"means_only_no_distributions","production_release_enabled":False}
    body=canonical(dict(metadata=metadata,players=projections))
    digest=sha256(body).hexdigest()
    table_schema=pa.schema([("player_id",pa.int64()),("gameweek",pa.int64()),("xpts",pa.float64()),
                            ("expected_minutes",pa.float64()),("fixture_count",pa.int64()),
                            ("official_ep_next",pa.float64()),("position",pa.string())],
                           metadata={b"canonical_json_sha256":digest.encode(),b"scope":b"shadow_only"})
    table=pa.Table.from_pylist(projections,schema=table_schema)
    sink=pa.BufferOutputStream()
    pq.write_table(table,sink,compression="zstd")
    parquet=sink.getvalue().to_pybytes()
    reader=pq.ParquetFile(pa.BufferReader(parquet))
    try:
        if not reader.read(use_threads=False).equals(table,check_metadata=True):
            raise RuntimeError("Player estimate Parquet did not round-trip")
    finally:
        reader.close()
    folder=Path(output)/digest
    _write_once(folder/"player_estimates.json",body)
    _write_once(folder/"player_estimates.parquet",parquet)
    receipt={**metadata,"json_sha256":digest,"parquet_sha256":sha256(parquet).hexdigest(),"rows":len(projections)}
    _write_once(folder/"receipt.json",canonical(receipt))
    return receipt


def main():
    import argparse
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root",type=Path,default=Path("."))
    cli.add_argument("--output",type=Path,required=True)
    args=cli.parse_args()
    print(json.dumps(build_player_estimates(args.root,args.output),indent=2,allow_nan=False))


if __name__ == "__main__":
    main()
