"""Read-only Phase 4 evidence: archived replay and paired prospective capture.

No production model changes, output delivery, private inputs or automatic promotion.
The prospective pair shares official inputs and one information cutoff; V3 and V5
retain their different original provider/FDR dependencies. Disagreement is not accuracy.
"""
import argparse
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from hashlib import sha1, sha256
import json
from math import fsum, isclose, isfinite
from pathlib import Path
import subprocess
from urllib.request import Request, urlopen

try:
    from .evaluate_forecasts import unpack, score
except ImportError:
    from evaluate_forecasts import unpack, score
from fpl_vortex_core.adapters import portable_v5
from fpl_vortex_core.benchmark import openfootball_walkforward
from fpl_vortex_core.benchmark.player_cycle import _read_forecast, score_player_estimates
from fpl_vortex_core.ingestion.openfootball_history import read_archive
from fpl_vortex_core.ingestion.point_in_time import instant

PINS = {
    "forecast_archive/selected/2026-27/gw15.json.gz": "0a1962fafa07bceed5259044da3dc9529b92f3e8",
    "forecast_archive/settlements/2026-27/gw15.json.gz": "af9a5b2610bb01c1ba08ab706c4e2c6edcf7abfd",
    "reports/forecast_evaluation/2026-27/gw15-h01.json": "9d97415524eafc86636782255bb756a9542d8032",
    "historical_evidence/continuous_shadow/player/forecasts/9a7e922e56e08a0b11f0767dafe04d796da8aac8294997f4b3911ff343643888.json.gz": "7527f2f7c10622e34b956a713d3ca6cd4e03ab17",
    "historical_evidence/phase1_validation/openfootball_team_outcomes.json.gz": "e78ded566a094e624dc0b17caba5750ab7f7eea4",
    "historical_evidence/phase1_validation/openfootball_team_benchmark.json": "d09bd4a2029c739218827e5427fc9c2ada699663",
}
V3 = "VORTEX-V3-LIVE-ROLE-VERIFIED-DEFCON"
V5 = portable_v5.MODEL_ID
FDR_URL = "https://raw.githubusercontent.com/mukundacity-glitch/fpl-site/main/data/fdr/forecasts.json"


def pinned(root, name):
    path = Path(root)/name
    data = path.read_bytes()
    if sha1(f"blob {len(data)}\0".encode()+data).hexdigest()!=PINS[name]:
        raise ValueError("Archived source bytes changed: "+name)
    return path


def historical(root):
    """Recompute genuine archived evidence; never compare unmatched origins."""
    root = Path(root)
    paths = {name:pinned(root,name) for name in PINS}
    v3 = unpack(paths["forecast_archive/selected/2026-27/gw15.json.gz"])
    settled = unpack(paths["forecast_archive/settlements/2026-27/gw15.json.gz"])
    if v3["payload"]["metadata"]["selected_math"]["player_forecast"] != V3:
        raise ValueError("Wrong archived V3 identity")
    v3_score = score(v3,{15:settled},1)
    expected = json.loads(paths["reports/forecast_evaluation/2026-27/gw15-h01.json"].read_bytes())
    if v3_score != expected:
        raise ValueError("Independent selected-model replay differs from committed score")
    shadow = _read_forecast(root/"historical_evidence/continuous_shadow/player",
        "9a7e922e56e08a0b11f0767dafe04d796da8aac8294997f4b3911ff343643888")
    actual = settled["payload"]
    shadow_score = score_player_estimates(shadow,
        event=dict(id=actual["gameweek"],finished=True,data_checked=True,deadline_time=actual["deadline"]),
        outcomes=dict(elements=[dict(id=r["player_id"],stats=r) for r in actual["players"]]),
        settled_at=actual["settled_at"])
    if shadow_score is None or shadow["metadata"]["season"] != actual["season"]:
        raise ValueError("Archived shadow forecast and settlement disagree")
    name = "historical_evidence/phase1_validation/openfootball_team_outcomes.json.gz"
    team = openfootball_walkforward.evaluate(read_archive(paths[name],
        expected_sha256=sha256(paths[name].read_bytes()).hexdigest()))
    archived_team = json.loads(paths["historical_evidence/phase1_validation/openfootball_team_benchmark.json"].read_bytes())
    for family, metrics in team["holdout"].items():
        for key, value in metrics.items():
            if not isclose(value,archived_team["holdout"][family][key],rel_tol=1e-10,abs_tol=1e-12):
                raise ValueError("Independent team holdout differs from archived evidence")
    return dict(scope="archived_research_recalculation",source_git_blobs=PINS,
        selected_v3_gw15=v3_score,archived_website_shadow_gw15=shadow_score,
        team_date_ordered_holdout=team,
        same_cutoff_v3_v5_settled_origins=0,
        selection="retain_existing_incumbents",promotion_allowed=False,
        production_release_enabled=False,
        limitations=["Selected V3 and archived website shadow have different cutoffs and model identities.",
                     "The archived website shadow is not authenticated as portable V5.",
                     "The team-only replay is historical reconstruction, not the full original FDR model."])


def _indexed(rows):
    out={}
    for row in rows:
        key=tuple(row[k] for k in ("gameweek","player_id","fixture_id"))
        if any(type(v) is not int or v<=0 for v in key) or key in out:
            raise ValueError("Invalid or duplicate fixture identity")
        if (type(row["team_id"]) is not int or row["team_id"]<=0
                or type(row["xpts"]) not in (int,float) or not isfinite(row["xpts"])
                or type(row["expected_minutes"]) not in (int,float)
                or not isfinite(row["expected_minutes"]) or not 0<=row["expected_minutes"]<=90):
            raise ValueError("Invalid fixture prediction")
        out[key]=row
    return out


def match_predictions(v3_rows,v5_rows):
    """Strict common cohort. Never report disagreement as forecast error."""
    a,b=_indexed(v3_rows),_indexed(v5_rows)
    if not a or a.keys()!=b.keys():
        raise ValueError("Model fixture coverage differs; comparison blocked")
    paired=[]
    for key in sorted(a):
        x,y=a[key],b[key]
        if x["team_id"]!=y["team_id"]:
            raise ValueError("Model team identity differs")
        paired.append(dict(gameweek=key[0],player_id=key[1],fixture_id=key[2],
                           team_id=x["team_id"],v3_xpts=x["xpts"],v5_xpts=y["xpts"],
                           v3_xmins=x["expected_minutes"],v5_xmins=y["expected_minutes"]))
    return paired


def capture(core_root, *, horizon=10):
    """Compute both models locally from a single coherently captured official snapshot."""
    from fpl_vortex_core.ingestion.original_day3_feature_evidence import capture_role_inputs, fetch_uncached
    from fpl_vortex_core.publishing.current_predictions import team_observations, player_observations
    from fpl_vortex_core.publishing.selected_rate_inputs import compute
    from fpl_vortex_core.adapters.day3_team_prior import roster_context
    from fpl_vortex_core.master import calculate_predictions, PROFILE

    if PROFILE["player_forecast"]!=V3:
        raise ValueError("Unexpected selected V3 model")
    core_root=Path(core_root)
    provider=subprocess.check_output(["git","-C",str(core_root),"rev-parse","HEAD"],text=True).strip()
    if subprocess.check_output(["git","-C",str(core_root),"status","--porcelain"],text=True).strip():
        raise ValueError("Provider checkout modified")
    # Read public incumbent team context before capturing the common cutoff.
    req=Request(FDR_URL,headers={"Accept":"application/json","Cache-Control":"no-cache",
                                 "User-Agent":"VORTEX-Phase4-research"})
    with urlopen(req,timeout=30) as response:
        raw=response.read(2_000_001)
    fdr_observed=datetime.now(timezone.utc)
    if not 0<len(raw)<=2_000_000:
        raise ValueError("Invalid public FDR payload size")
    feed=json.loads(raw)
    official_times=[]
    def load(route):
        result=fetch_uncached(route)
        official_times.append(result[2])
        return result
    src=capture_role_inputs(load=load,include_recent_minutes=True,include_bps_history=True,
        include_phase10_availability=True,include_raw_observations=True,allow_pending_history=True)
    cutoff=instant(src["cutoff"])
    deadline=instant(src["deadline"])
    if not timedelta(0)<=cutoff-fdr_observed<=timedelta(minutes=4):
        raise ValueError("Incumbent FDR observation not inside paired capture window")
    if not src["history_gws"]:
        raise ValueError("No settled history")
    boot,fixtures=src["bootstrap"],src["official_fixtures"]
    season,gw=src["day3_bps"]["season"],src["target_gw"]
    snap=dict(as_of=cutoff.isoformat(),official_observed_at=min(official_times).isoformat(),
              bootstrap=boot,fixtures=fixtures,fdr=feed)
    v5=portable_v5.run_snapshot(snap,model_id=V5,horizon=horizon)
    _,obs=compute(core_root,players=src["rows"],fixtures=src["settled_fixtures"],
        season=season,cutoff=src["cutoff"],settled_gameweeks=src["history_gws"],include_observations=True)
    matches,prior,previous,excluded=team_observations(core_root,boot,obs["team_matches"],season)
    roster,gws,dc,_=player_observations(src)
    context=roster_context(boot["teams"],prior,src["cutoff"])
    selected=calculate_predictions(notebook=None,team_match_rows=matches,team_context_rows=context,
        player_rows=roster,role_rows=obs["role_rows"],player_match_rows=obs["player_match_rows_raw"],
        gameweek_rows=gws,defcon_rows=dc,fixtures=src["remaining_fixtures"],
        team_codes={t["id"]:t["code"] for t in boot["teams"]},previous_season=previous,
        current_season=season,settled_gameweeks=src["history_gws"],target_gameweek=gw,
        as_of=src["cutoff"],injuries=[dict(team_id=p["team_id"],player_id=p["player_id"]) for p in roster if p["status"]=="i"],
        suspensions=[dict(team_id=p["team_id"],player_id=p["player_id"]) for p in roster if p["status"]=="s"],
        include_return_distributions=False)
    end=min(38,gw+horizon-1)
    if (v5["metadata"]["season"],v5["metadata"]["start_gameweek"],v5["metadata"]["through_gameweek"])!=(season,gw,end):
        raise ValueError("Different model origin or horizon")
    frame=selected["player_fixture"]
    left=[dict(gameweek=int(r.gameweek),player_id=int(r.player_id),fixture_id=int(r.fixture_id),
        team_id=int(r.team_id),xpts=float(r.fixture_expected_points),expected_minutes=float(r.expected_minutes))
        for r in frame.itertuples() if gw<=r.gameweek<=end]
    pair=match_predictions(left,v5["player_fixture"])
    finished=datetime.now(timezone.utc)
    if not cutoff<=finished<deadline or finished-cutoff>timedelta(minutes=30):
        raise ValueError("Paired forecasts crossed deadline or capture age")
    by_week=defaultdict(list)
    for r in pair:
        by_week[r["player_id"],r["gameweek"]].append(r)
    player_index={p["id"]:p for p in boot["elements"]}
    weekly=[]
    seen=set()
    for r in v5["player_gameweek"]:
        pid,g=r["player_id"],r["gameweek"]
        key=(pid,g)
        if key in seen or pid not in player_index:
            raise ValueError("Invalid weekly identity")
        seen.add(key)
        parts=by_week[key]
        if len(parts)!=r["fixture_count"]:
            raise ValueError("Weekly coverage differs")
        unknown=r["coverage"]=="pending"
        p=player_index[pid]
        if p["team"]!=r["team_id"]:
            raise ValueError("Weekly roster mismatch")
        xp=round(sum(x["v5_xpts"] for x in parts),2)
        if not unknown and (not isclose(xp,r["xpts"],abs_tol=1e-8)
             or sum(x["v5_xmins"] for x in parts)!=r["expected_minutes"]):
            raise ValueError("V5 weekly totals differ")
        ep=p.get("ep_next")
        ep=float(ep) if ep not in (None,"") else None
        if ep is not None and not isfinite(ep):
            raise ValueError("Invalid official baseline")
        weekly.append(dict(player_id=pid,player_code=p["code"],team_id=r["team_id"],
             position=p["element_type"],gameweek=g,fixture_ids=sorted(x["fixture_id"] for x in parts),
             coverage=r["coverage"],v3_xpts=None if unknown else fsum(x["v3_xpts"] for x in parts),
             v5_xpts=None if unknown else r["xpts"],v3_xmins=None if unknown else fsum(x["v3_xmins"] for x in parts),
             v5_xmins=None if unknown else r["expected_minutes"],official_ep_next=ep if g==gw else None))
    if seen!={(pid,g) for pid in player_index for g in range(gw,end+1)}:
        raise ValueError("Incomplete common weekly cohort")
    inputs=dict(official_source_sha256=src["source_sha256"],official_snapshot_id=src["snapshot_id"],
        v5_snapshot_sha256=v5["metadata"]["snapshot_sha256"],v5_fdr_sha256=sha256(raw).hexdigest(),
        v5_fdr_observed_at=fdr_observed.isoformat(),v5_fdr_as_of=feed["as_of_utc"],
        v3_provider_commit=provider,v3_provider_file_sha256=obs["source_sha256"],
        excluded_red_card_matches=excluded)
    result=dict(metadata=dict(scope="prospective_paired_research_no_consumer_activation",
        season=season,origin_gameweek=gw,through_gameweek=end,deadline=src["deadline"],
        information_cutoff=cutoff.isoformat(),calculated_at=finished.isoformat(),
        engine_commit=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
        v3_model=V3,v5_model=V5,v5_source_blob=portable_v5.MODEL_BLOB,
        scoring_season=season,inputs=inputs,input_sha256=sha256(portable_v5.canonical(inputs)).hexdigest(),
        promotion_allowed=False,production_release_enabled=False,
        comparison_scope="shared official snapshot and cutoff; distinct original model-specific provider/FDR inputs"),
        player_fixture=pair,player_gameweek=weekly)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--core-root",type=Path)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    out=capture(args.core_root) if args.core_root else historical(args.root)
    raw=portable_v5.canonical(out)+b"\n"
    with args.output.open("xb") as stream:
        stream.write(raw)
    if args.core_root:
        print(json.dumps(dict(metadata=out["metadata"],fixture_rows=len(out["player_fixture"]),
            weekly_rows=len(out["player_gameweek"]),sha256=sha256(raw).hexdigest()),sort_keys=True))
    else:
        print(json.dumps(dict(selected_v3_gw15=out["selected_v3_gw15"]["player"],
            archived_website_shadow=out["archived_website_shadow_gw15"]["paired"],
            team_holdout=out["team_date_ordered_holdout"]["holdout"],
            same_cutoff_v3_v5_settled_origins=0,selection=out["selection"]),sort_keys=True))


if __name__=="__main__":
    main()
