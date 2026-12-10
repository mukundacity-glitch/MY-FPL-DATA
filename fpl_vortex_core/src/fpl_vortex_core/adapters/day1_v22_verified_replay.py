"""Read-only Day 1 V2.2 rehearsal against the producer's pre-deadline GW15 archive.
Rebuild team attacking allocations, then recompute analytic player fixture xPts
and the 1,600-draw original return kernel. Do not guess missing role history.
This is an archived run, not a new forecast or release permission.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
from .original_day1 import fixture_projection
from .original_shared_return_replay import load_gw15_roles, support_independent
from ..ingestion.point_in_time import instant

HASHES={
    "manifest":"c579f5a88440159e8cd76cedcfae820821cbb49510bbc9d08e571363538208c4",
    "phase10_player_features":"9f33f1efaae9836244c5ad5b2a29437f4a2fcdb358159f67291356e59e2b1c6a",
    "player_fixture_forecast":"1e46558ecbe8e57bcffeecabafaa3a79ca08d92120ee25a64ce38e685ab4fc2a",
}
PROB_FIELDS=("return_mc_mean","return_mc_std","return_p10","return_p25","return_p50",
             "return_p75","return_p90","prob_10_plus","prob_15_plus")


def allocate(roster, *, lambda_nonpenalty, lambda_penalty, assists_per_goal):
    """Incumbent team-share formula; no equal allocation when the evidence is absent."""
    rates=(lambda_nonpenalty,lambda_penalty,assists_per_goal)
    if not roster or any(not math.isfinite(v) or v<0 for v in rates) or assists_per_goal>1:
        raise ValueError("missing or invalid original team allocation")
    goal=[];assist=[];pen=[]
    for p in roster:
        if any(not math.isfinite(p[k]) or p[k]<0 for k in ("expected_minutes","npxg_per90","xa_per90","penalty_taker_probability")):
            raise ValueError("missing or negative player allocation component")
        if p["expected_minutes"]>90 or p["penalty_taker_probability"]>1:
            raise ValueError("invalid minutes or penalty role")
        goal.append(p["expected_minutes"]*p["npxg_per90"]/90)
        assist.append(p["expected_minutes"]*p["xa_per90"]/90)
        pen.append(p["penalty_taker_probability"])
    if len({p["player_id"] for p in roster})!=len(roster) or sum(pen)>1+1e-8:
        raise ValueError("duplicate player or inconsistent penalty roles")
    gt,at=sum(goal),sum(assist)
    if not gt or not at:return {}
    return {p["player_id"]:{
        "expected_nonpenalty_goals":lambda_nonpenalty*g/gt,
        "expected_penalty_goals":lambda_penalty*ps,
        "assist_points":3*lambda_nonpenalty*assists_per_goal*a/at,
    } for p,g,a,ps in zip(roster,goal,assist,pen)}


DEC7_CORE_COMMIT="f20328972b75f72d8e1e3e44b93bad56d826d514"
DEC7_ROLE_MAP="2859d552894b0a8cb5f668d088906544b4d53fb6c4db0e6fecac2c7e0b4063fc"


def audit(directory, *, core_root=None):
    def read(name):
        b=(Path(directory)/(name+".json")).read_bytes()
        if sha256(b).hexdigest()!=HASHES[name]:raise ValueError("Wrong input bytes: "+name)
        return json.loads(b)
    m=read("manifest");features=read("phase10_player_features");rows=read("player_fixture_forecast")
    if m["season"]!="2026-27" or m["phase_versions"]["phase10"]!="VORTEX-V2.2-PLAYER-XPTS-HARDENED-DISTRIBUTION":
        raise ValueError("Wrong source version")
    if m["is_pre_deadline"] is not True or instant(m["forecast_timestamp"])>=instant(m["deadline_time"]):
        raise ValueError("Original edition was not pre-deadline")
    if sha256(json.dumps(features,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()!=m["input_manifest"]["phase10_player_features"]["sha256"]:
        raise ValueError("Role features do not match original package")
    roster=defaultdict(list);byid={}
    for p in features:
        if p["player_id"] in byid:raise ValueError("duplicate features")
        roster[p["team_id"]].append(p);byid[p["player_id"]]=p
    groups=defaultdict(list);seen=set()
    for r in rows:
        key=(r["fixture_id"],r["player_id"])
        if key in seen:raise ValueError("duplicate fixture identity")
        seen.add(key)
        groups[r["fixture_id"],r["team_id"]].append(r)
    histories={}
    if core_root is not None:
        timestamps={r["forecast_timestamp"] for r in rows}
        if len(timestamps)!=1:raise ValueError("mixed team forecast timestamps")
        roles=load_gw15_roles(core_root,expected_map_sha=DEC7_ROLE_MAP,cutoff_utc=timestamps.pop(),include_previous=True)
        histories={int(code):tuple(group[["minutes_played","recency_weight"]].itertuples(index=False,name=None))
                   for code,group in roles.groupby("player_code")}
    counts=Counter();mismatches=Counter()
    same=lambda a,b:math.isclose(a,b,abs_tol=1e-8,rel_tol=1e-9)
    for (fid,tid),batch in groups.items():
        first=batch[0]
        for k in ("team_nonpenalty_projected_goals","team_penalty_projected_goals","fpl_assist_per_goal_rate"):
            if any(r[k]!=first[k] for r in batch):raise ValueError("mixed team allocation inputs")
        if {r["player_id"] for r in batch}!={p["player_id"] for p in roster[tid]}:
            raise ValueError("incomplete fixture squad")
        alloc=allocate(roster[tid],lambda_nonpenalty=first["team_nonpenalty_projected_goals"],
                       lambda_penalty=first["team_penalty_projected_goals"],assists_per_goal=first["fpl_assist_per_goal_rate"])
        for r in batch:
            pid=r["player_id"];p=byid[pid]
            if (r["player_code"],r["position"])!=(p["player_code"],p["position"]) or r["model_version"]!=m["phase_versions"]["phase10"]:
                raise ValueError("fixture features mismatch")
            if not alloc:
                if r["calculation_status"]!="BLOCKED_INSUFFICIENT_PLAYER_ROLE_ATTACK_EVIDENCE" or r["fixture_expected_points"] is not None:
                    raise ValueError("false allocation success")
                counts["expected_blocked_rows"]+=1
                continue
            a=alloc[pid]
            if r["calculation_status"]!="READY" or not all(same(r[k],v) for k,v in a.items()):
                mismatches["allocation"]+=1
                continue
            counts["matched_allocations"]+=1
            independent=(support_independent(r["appearance_probability"],r["sixty_minute_probability"],r["expected_minutes"])
                         or p["role_observations"]==0)
            if not independent and r["player_code"] not in histories:
                counts["excluded_missing_role_history"]+=1
                continue
            for k in ("expected_minutes","appearance_probability","sixty_minute_probability"):
                if not same(p[k],r[k]):raise ValueError("inconsistent prepared minutes")
            res=fixture_projection({**r,**a},p,histories.get(r["player_code"],()) if not independent else (),season=m["season"])
            bad=[k for k in ("fixture_expected_points",*PROB_FIELDS) if not same(res[k],r[k])]
            if bad:
                mismatches.update(bad)
                counts["mismatched_points_or_distribution_rows"]+=1
            else:
                counts["matched_points_and_distribution_rows"]+=1
                counts["matched_positive_minutes"]+=int(r["expected_minutes"]>0)
    return {"snapshot_id":m["snapshot_id"],"model":m["phase_versions"]["phase10"],"fixture_rows":len(rows),
            "fixtures":len({r["fixture_id"] for r in rows}),"players":len(byid),"fixture_count_horizon_gws":sorted({r["gameweek"] for r in rows}),
            "source_sha256":HASHES,"mismatch_fields":dict(mismatches),**counts}


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("archive",type=Path)
    cli.add_argument("--core-root",type=Path,help="Optional reconstructed point-in-time public role archive")
    args=cli.parse_args()
    result=audit(args.archive,core_root=args.core_root)
    if args.core_root is not None:
        result.update(role_source_candidate_commit=DEC7_CORE_COMMIT,role_source_blob_map_sha256=DEC7_ROLE_MAP,
                      role_source_is_inferred_predeadline_commit=True)
    print(json.dumps(result,indent=2))
    if result["mismatch_fields"]: raise SystemExit(1)
