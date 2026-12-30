"""Immutable research-only export of the verified six-round generic Wildcard scenario."""
from hashlib import sha256
import json
import math
from pathlib import Path
from ..benchmark.fdr_cycle import canonical, _write_once

PIN = "ae0921604b3c75cd11dc306238a22a4cd46d836287933ad1b3580bd93d1be9d3"
SOURCE = "historical_evidence/phase1_validation/original_wildcard_prospective_dec09.json"


def build(root):
    raw=(Path(root)/SOURCE).read_bytes()
    if sha256(raw).hexdigest()!=PIN:
        raise ValueError("Unrecognized decision evidence")
    r=json.loads(raw)
    for flag in ("forecasts_freshly_generated","matched_historical_eligibility_verified","production_release_enabled","published"):
        if r[flag] is not False:raise ValueError("Decision evidence scope changed")
    squad=r["squad"];weeks=r["weeks"]
    if len(squad)!=15 or len(set(squad))!=15 or [w["gameweek"] for w in weeks]!=list(range(15,21)):
        raise ValueError("Invalid squad/horizon")
    recs=[];sides=[]
    for w,oracle in zip(weeks,r["independent_exhaustive_starting_xi"]["weeks"],strict=True):
        xi=set(w["xi_ids"]);c=w["captain"];v=w["vice_captain"];gw=w["gameweek"]
        if len(w["xi_ids"])!=11 or len(xi)!=11 or not xi<=set(squad) or not {c,v}<=xi or c==v:
            raise ValueError("Illegal lineup identities")
        xp=w["independent_captain_adjusted_xpts"]
        if oracle["gameweek"]!=gw or not math.isclose(xp,oracle["conditional_max"],abs_tol=1e-8,rel_tol=0):
            raise ValueError("Independent score mismatch")
        sides.append(dict(gameweek=gw,captain=c,vice_captain=v,captain_adjusted_xpts=xp))
        recs.extend(dict(gameweek=gw,player_id=i,starts=i in xi,captain=i==c,vice_captain=i==v)
                    for i in sorted(squad))
    return dict(schema_version="wildcard-prospective-decision-v1",source_sha256=PIN,model_version=r["model_version"],
                scope=r["scope"],sources=r["input_sources"],season="2026-27",budget_tenths=r["budget_tenths"],
                cost_tenths=r["actual_cost_tenths"],optimization_claim=r["optimization_claim"],
                bench_order_verified=False,production_release_enabled=False,personalized=False,
                transfer_advice=None,chip_recommendation=None,weekly_plans=sides,player_decisions=recs)


def export(root, output):
    import pyarrow as pa
    import pyarrow.parquet as pq
    doc=build(root);raw=canonical(doc);uid=sha256(raw).hexdigest();dest=Path(output)/uid
    _write_once(dest/"decision.json",raw)
    hashes={}
    for key,fields in (("weekly_plans",(("gameweek",pa.int64()),("captain",pa.int64()),("vice_captain",pa.int64()),
                                         ("captain_adjusted_xpts",pa.float64()))),
                       ("player_decisions",(("gameweek",pa.int64()),("player_id",pa.int64()),("starts",pa.bool_()),
                                            ("captain",pa.bool_()),("vice_captain",pa.bool_())))):
        schema=pa.schema(fields,metadata={b"decision_sha256":uid.encode(),b"scope":b"generic_prospective_research"})
        table=pa.Table.from_pylist(doc[key],schema=schema);sink=pa.BufferOutputStream()
        pq.write_table(table,sink,compression="zstd")
        payload=sink.getvalue().to_pybytes();p=dest/(key+".parquet");_write_once(p,payload)
        with pq.ParquetFile(p) as reader:
            back=reader.read(use_threads=False)
        if not back.equals(table,check_metadata=True) or back.to_pylist()!=doc[key]:
            raise ValueError("Decision export read-back mismatch")
        hashes[p.name]=sha256(payload).hexdigest()
    _write_once(dest/"receipt.json",canonical(dict(json_sha256=uid,parquet_sha256=hashes,rows={k:len(doc[k])
               for k in ("weekly_plans","player_decisions")},production_release_enabled=False)))
    return dest
