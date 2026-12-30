"""Long-horizon research tables from the authentic Day 1 V2.2 fixture edition.

These are historical analytical totals, not current recommendations, an
eligibility roster, or a replacement for Day 3 V3. No sum fills missing
fixtures, missing values or quantiles.
"""
from collections import defaultdict
from hashlib import sha256
import json
from math import fsum, isfinite
from pathlib import Path

from ..adapters.day1_v22_verified_replay import HASHES
from ..benchmark.fdr_cycle import _write_once, canonical
from ..ingestion.point_in_time import instant

WINDOWS=(1,3,5,6,8)
MODEL="VORTEX-V2.2-PLAYER-XPTS-HARDENED-DISTRIBUTION"
STATS=("analytical_xpts","expected_minutes","expected_goals","expected_assists")


def _forecast_stats(row):
    pairs={"fixture_expected_points":"analytical_xpts","expected_minutes":"expected_minutes",
           "expected_nonpenalty_goals":"expected_nonpenalty_goals","expected_penalty_goals":"expected_penalty_goals",
           "assist_points":"assist_points"}
    results={}
    for field,name in pairs.items():
        value=row[field]
        if type(value) not in (float,int) or not isfinite(value) or (field!="fixture_expected_points" and value<0):
            raise ValueError("Missing or invalid analytical fixture forecast")
        results[name]=float(value)
    if results["expected_minutes"]>90:
        raise ValueError("Fixture projected minutes exceed 90")
    return {k:results[k] for k in ("analytical_xpts","expected_minutes")} | {
        "expected_goals":fsum((results["expected_nonpenalty_goals"],results["expected_penalty_goals"])),
        "expected_assists":results["assist_points"]/3.0,
    }


def _load(root, key):
    raw=(Path(root)/(key+".json")).read_bytes()
    if sha256(raw).hexdigest()!=HASHES[key]:
        raise ValueError(f"Wrong pinned archive source: {key}")
    return json.loads(raw)


def _pid(value):
    if type(value) is not int or value <= 0:
        raise ValueError("Invalid archive player or fixture identifier")
    return value


def aggregate(manifest, features, rows, calendar, *, horizons=WINDOWS):
    """Count every original forecast fixture and fail closed on incomplete coverage."""
    if (manifest["season"]!="2026-27" or manifest["phase_versions"]["phase10"]!=MODEL
            or manifest["is_pre_deadline"] is not True or not instant(manifest["forecast_timestamp"])<instant(manifest["deadline_time"])):
        raise ValueError("Not a supported original pre-deadline edition")
    start=manifest["gameweek"]
    if type(start) is not int or not 1<=start<=38 or (not horizons
            or any(type(n) is not int or n not in WINDOWS for n in horizons)
            or len(set(horizons))!=len(horizons)):
        raise ValueError("Unsupported gameweek horizons")
    club_players=defaultdict(set)
    identities={}
    for p in features:
        pid,club=_pid(p["player_id"]),_pid(p["team_id"])
        if pid in identities:
            raise ValueError("Repeated original player identity")
        identities[pid]=(club,p["player_code"],p["position"])
        club_players[club].add(pid)
    fixtures={}
    by_fixture=defaultdict(set)
    player_round=defaultdict(list)
    stamps=set()
    for r in rows:
        pid,fid=_pid(r["player_id"]),_pid(r["fixture_id"])
        gw,club,opp=r["gameweek"],_pid(r["team_id"]),_pid(r["opponent_team_id"])
        stamp=instant(r["forecast_timestamp"])
        if (type(gw) is not int or not start<=gw<=38 or r["is_pre_deadline_data"] is not True or r["model_version"]!=MODEL
                or not stamp<=instant(manifest["forecast_timestamp"]) or club==opp
                or identities.get(pid)!=(club,r["player_code"],r["position"])
                or r["venue"] not in ("H","A")):
            raise ValueError("Player fixture origin or identity conflicts")
        match=(gw,club,opp) if r["venue"]=="H" else (gw,opp,club)
        if fixtures.setdefault(fid,match)!=match or pid in by_fixture[fid]:
            raise ValueError("Conflicting or repeated player fixture")
        by_fixture[fid].add(pid)
        stamps.add(stamp)
        if r["calculation_status"]=="READY":
            fields=_forecast_stats(r)
        else:
            if r["calculation_status"]!="BLOCKED_INSUFFICIENT_PLAYER_ROLE_ATTACK_EVIDENCE" or r["fixture_expected_points"] is not None:
                raise ValueError("Unsupported blocked fixture record")
            fields=None
        player_round[pid,gw].append((fid,fields))
    if len(stamps)!=1 or set(club_players)!={team for _,h,a in fixtures.values() for team in (h,a)}:
        raise ValueError("Missing or mixed Day 1 fixture generation")
    pinned=manifest["input_manifest"]["fixtures_raw"]
    timetable_digest=sha256(canonical(calendar)).hexdigest()
    if len(calendar)!=pinned["rows"] or timetable_digest!=pinned["sha256"]:
        raise ValueError("Original timetable does not match producer manifest")
    expected, calendar_ids, unresolved = {},set(),0
    for match in calendar:
        fid=_pid(match["id"])
        if fid in calendar_ids:
            raise ValueError("Duplicated original FPL fixture identifier")
        calendar_ids.add(fid)
        gw=match["event"]
        if gw is None:
            unresolved+=1
        elif type(gw) is not int or not 1<=gw<=38:
            raise ValueError("Invalid original FPL gameweek")
        elif gw>=start:
            if (match["finished"] is not False or match.get("started") is True
                    or match["team_h_score"] is not None or match["team_a_score"] is not None
                    or match["is_pre_deadline_data"] is not True):
                raise ValueError("Original future fixture already started or not pre-deadline")
            expected[fid]=(gw,match["team_h"],match["team_a"])
    if expected!=fixtures:
        raise ValueError("Forecasted fixtures do not match the original pinned FPL timetable")
    # Completeness is proven for assigned fixtures in the same frozen edition.
    matches={(h,a) for _,h,a in fixtures.values()}
    club_ids=set(club_players)
    if (len(club_ids)!=20 or len(matches)!=len(fixtures)
            or any(sum(h==t for h,_ in matches)>19 or sum(a==t for _,a in matches)>19 for t in club_ids)):
        raise ValueError("Invalid Premier League schedule in original fixture archive")
    # The snapshot does not claim completeness against a subsequently amended feed.
    for f,(g,h,a) in fixtures.items():
        if h not in club_players or a not in club_players or by_fixture[f] != club_players[h]|club_players[a]:
            raise ValueError("Incomplete archived fixture roster (not a blank)")
    archived_rounds={g for g,_,_ in fixtures.values()}
    if not archived_rounds:
        raise ValueError("No scheduled fixtures for this edition")
    data=[]
    for pid in sorted(identities):
        club,code,pos=identities[pid]
        for n in horizons:
            end=min(38,start+n-1)
            parts=[x for gw in range(start,end+1) for x in player_round[pid,gw]]
            entries=[x[1] for x in parts if x[1] is not None]
            if len(parts)!=len(entries):
                status="blocked_missing_role_evidence"
            elif not entries:
                status="no_fixture_in_original_archive"
            else:
                status="archived_analytical_projection"
            values={key:fsum(x[key] for x in entries) if status=="archived_analytical_projection" else None for key in STATS}
            data.append(dict(season=manifest["season"],player_id=pid,player_code=code,club_id=club,position=pos,
                    start_gameweek=start,end_gameweek=end,requested_gameweeks=n,fixture_count=len(parts),
                    scored_fixture_count=len(entries),status=status,**values))
    meta=dict(scope="archived_day1_analytical_comparison_only",season=manifest["season"],gameweek=start,
              model=MODEL,source_snapshot_id=manifest["snapshot_id"],generation_at=next(iter(stamps)).isoformat(),
              forecast_frozen_at=manifest["forecast_timestamp"],target_deadline=manifest["deadline_time"],
              source_sha256=HASHES,fixture_rows=len(rows),fixtures=len(fixtures),players=len(identities),
              windows=list(horizons),production_release_enabled=False,optimization_eligibility_verified=False,
              original_timetable_sha256=timetable_digest, unassigned_fixtures=unresolved,
              later_schedule_confirmed=False, horizon_quantiles_available=False)
    return {"metadata":meta,"rows":data}


def export(source_dir, output):
    import pyarrow as pa
    import pyarrow.parquet as pq

    calendar=json.loads((Path(source_dir)/"fixtures_raw.json").read_bytes())
    report=aggregate(*(_load(source_dir,name) for name in ("manifest","phase10_player_features","player_fixture_forecast")),calendar)
    payload=canonical(report)
    uid=sha256(payload).hexdigest()
    folder=Path(output)/uid
    integer={"player_id","player_code","club_id","start_gameweek","end_gameweek","requested_gameweeks","fixture_count","scored_fixture_count"}
    schema=pa.schema([(k,pa.int64() if k in integer else pa.float64() if k in STATS else pa.string())
        for k in report["rows"][0]],metadata={b"scope":b"archived_unreleased",b"json_sha256":uid.encode()})
    t=pa.Table.from_pylist(report["rows"],schema=schema)
    sink=pa.BufferOutputStream()
    pq.write_table(t,sink,compression="zstd")
    binary=sink.getvalue().to_pybytes()
    j,p=folder/"horizons.json",folder/"horizons.parquet"
    _write_once(j,payload)
    _write_once(p,binary)
    reader=pq.ParquetFile(p)
    try:
        if sha256(j.read_bytes()).hexdigest()!=uid or not reader.read(use_threads=False).equals(t,check_metadata=True):
            raise ValueError("Archived horizon output failed read-back")
    finally:
        reader.close()
    receipt=dict(**report["metadata"],json_sha256=uid,parquet_sha256=sha256(binary).hexdigest(),
                 rows=len(report["rows"]),available_by_window={str(n):sum(
                     r["requested_gameweeks"]==n and r["status"]=="archived_analytical_projection" for r in report["rows"])
                     for n in WINDOWS})
    _write_once(folder/"receipt.json",canonical(receipt)+b"\n")
    return receipt


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(export(args.source,args.output),indent=2))
