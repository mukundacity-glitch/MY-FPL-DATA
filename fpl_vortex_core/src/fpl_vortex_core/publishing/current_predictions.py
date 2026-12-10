"""Refresh observed statistics and calculate original model predictions through GW38.

Previous-season match evidence only initializes team priors; no historical
forecast or released-forecast lookup is used. All player inputs are current
season. No presentation, media or external publishing code.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess

import pandas as pd

from ..adapters.day3_team_prior import roster_context
from ..adapters.day3_bps import FIELDS
from ..ingestion.original_day3_feature_evidence import capture_role_inputs
from ..ingestion.settled_player_lines import fixture_lines
from ..master import calculate_predictions, PROFILE
from .selected_rate_inputs import compute, stamp, integer
from ..benchmark.fdr_cycle import canonical


def team_observations(root, official, provider, season):
    year=int(season[:4])
    previous=f"{year-1}-{year%100:02}"
    folder=Path(root)/"data"/f"{year-1}-{year}"
    prior=pd.read_csv(folder/"teams.csv").to_dict("records")
    current=official["teams"]
    codes={int(r["code"]):int(r["id"]) for r in current}
    prior_codes={int(r["code"]):codes.get(int(r["code"]),10000+int(r["code"])) for r in prior}
    rows=[]
    excluded=[]
    def append(matches,label,index):
        for m in matches:
            # Unknown red-card timing is not fabricated. Exclude affected
            # matches from this process-strength fit, not official settlements.
            if any(float(m[k+"_red_cards"])>0 for k in ("home","away")):
                excluded.append(str(m["match_id"]))
                continue
            sides={s:index[integer(m[s+"_team"])] for s in ("home","away")}
            values={}
            for s in sides:
                nx=float(m[s+"_non_penalty_xg"])
                values[s]=dict(npxg=nx,big_chances=float(m[s+"_big_chances"]),
                   set_piece_xg=float(m[s+"_xg_set_play"]),
                   penalty_xg=max(0.,float(m[s+"_expected_goals_xg"])-nx),
                   red_card_minutes=0.)
            for s,o,v in (("home","away","H"),("away","home","A")):
                a,b=values[s],values[o]
                rows.append(dict(season=label,team_id=sides[s],opponent_id=sides[o],
                    venue=v,match_date=stamp(str(m["kickoff_time"])).isoformat(),
                    npxg_for=a["npxg"],npxga=b["npxg"],
                    **{k+"_for":a[k] for k in ("big_chances","set_piece_xg","penalty_xg","red_card_minutes")},
                    **{k+"_against":b[k] for k in ("big_chances","set_piece_xg","penalty_xg","red_card_minutes")}))
    prior_files=folder/"By Tournament/Premier League"
    earlier=[]
    for gw in range(1,39):
        f=pd.read_csv(prior_files/f"GW{gw}"/"matches.csv")
        earlier.extend(f.loc[f.finished.eq(True)].to_dict("records"))
    if len(earlier)!=380 or len({r["match_id"] for r in earlier})!=380:
        raise ValueError("Incomplete preceding season team prior observations")
    append(earlier,previous,prior_codes)
    append(provider,season,codes)
    return rows,prior,previous,excluded


def player_observations(src):
    boot=src["bootstrap"]
    teams={t["id"]:t for t in boot["teams"]}
    positions={p["id"]:p["singular_name_short"].replace("GKP","GK") for p in boot["element_types"]}
    official={p["id"]:p for p in boot["elements"]}
    roster=[]
    for p in official.values():
        pos=positions[p["element_type"]]
        if pos not in ("GK","DEF","MID","FWD"):
            raise ValueError("Unsupported official roster position")
        roster.append(dict(player_id=p["id"],player_code=p["code"],team_id=p["team"],
            team_name=teams[p["team"]]["name"],player_name=p["web_name"],position=pos,
            price=p["now_cost"]/10,ownership_percent=float(p["selected_by_percent"]),
            status=p["status"],chance_of_playing_next_round=p["chance_of_playing_next_round"],
            starts=p["starts"],minutes=p["minutes"],
            **{k:p.get(k) for k in ("penalties_order","direct_freekicks_order","corners_and_indirect_freekicks_order")}))
    season=src["day3_bps"]["season"]
    fixtures={f["id"]:f for f in src["official_fixtures"]}
    gws,defcon,review=[],[],[]
    for gw,event in src["settled_events"].items():
        for e in event["elements"]:
            p=official.get(e["id"])
            if p is None:
                continue
            stats=e["stats"]
            lines=list(fixture_lines(e["explain"],fixtures,gw,reconcile_points=False))
            # Only assign historical club when the observed fixture proves
            # current club membership; otherwise leave team assist cohort unknown.
            actual_club=teams[p["team"]]["code"] if lines and all(
                p["team"] in (fixtures[x["fixture_id"]]["team_h"],fixtures[x["fixture_id"]]["team_a"])
                for x in lines) else None
            gws.append(dict(player_code=p["code"],season_label=season,gameweek=gw,
                historical_position=positions[p["element_type"]],season_team_code=actual_club,
                expected_assists=float(stats["expected_assists"]),total_points=stats["total_points"],
                **{k:stats[k] for k in FIELDS}))
            defcon.append(dict(player_id=p["id"],player_code=p["code"],event=gw,
                defcon_minutes=stats["minutes"],defcon_contributions=stats["defensive_contribution"],
                defcon_appearances=sum(x["minutes"]>0 for x in lines),
                defcon_hits=sum(x["dc_hit"] for x in lines)))
            if gw==max(src["history_gws"]):
                review.append(dict(player_id=p["id"],gameweek=gw,minutes=stats["minutes"],points=stats["total_points"]))
    return roster,gws,defcon,review


def run_live_pipeline(root, core_root, target_gw=None):
    root,core_root=Path(root),Path(core_root)
    source_commit=subprocess.check_output(["git","-C",str(core_root),"rev-parse","HEAD"],text=True).strip()
    if subprocess.check_output(["git","-C",str(core_root),"status","--porcelain"],text=True).strip():
        raise ValueError("Provider checkout is modified")
    src=capture_role_inputs(include_recent_minutes=True,include_bps_history=True,
        include_phase10_availability=True,include_raw_observations=True)
    boot,fixtures=src["bootstrap"],src["official_fixtures"]
    gw=src["target_gw"]
    if target_gw is not None and target_gw!=gw:
        raise ValueError("Requested target does not match the upcoming official gameweek")
    season=src["day3_bps"]["season"]
    _,obs=compute(core_root,players=src["rows"],fixtures=src["settled_fixtures"],
        season=season,cutoff=src["cutoff"],settled_gameweeks=src["history_gws"],include_observations=True)
    matches,prior,previous,excluded=team_observations(core_root,boot,obs["team_matches"],season)
    roster,gws,dc,review=player_observations(src)
    team_codes={t["id"]:t["code"] for t in boot["teams"]}
    context=roster_context(boot["teams"],prior,src["cutoff"])
    injuries=[dict(team_id=p["team_id"],player_id=p["player_id"]) for p in roster if p["status"]=="i"]
    suspensions=[dict(team_id=p["team_id"],player_id=p["player_id"]) for p in roster if p["status"]=="s"]
    forecasts=calculate_predictions(notebook=root/"legacy_benchmarks/v1/notebooks/DAY3_source.ipynb",
        team_match_rows=matches,team_context_rows=context,player_rows=roster,role_rows=obs["role_rows"],
        player_match_rows=obs["player_match_rows_raw"],gameweek_rows=gws,defcon_rows=dc,
        fixtures=src["remaining_fixtures"],team_codes=team_codes,previous_season=previous,
        current_season=season,settled_gameweeks=src["history_gws"],target_gameweek=gw,
        as_of=src["cutoff"],injuries=injuries,suspensions=suspensions,
        include_return_distributions=False)
    f=forecasts["player_fixture"]
    # Only requested mathematical quantities need to exist for every row.
    import numpy as np
    if not np.isfinite(f[["fixture_expected_points","expected_minutes"]].to_numpy(float)).all():
        raise ValueError("Nonfinite selected forecast")
    expected={(p["player_id"],x["fixture_id"]) for x in forecasts["team_forecasts"]["team_goals"]
              for p in roster if p["team_id"] in (x["home_team_id"],x["away_team_id"])}
    if set(zip(f.player_id,f.fixture_id))!=expected or len(f)!=len(expected):
        raise ValueError("Incomplete player fixture forecast")
    if datetime.now(timezone.utc)>=stamp(src["deadline"]):
        raise ValueError("Forecast crossed the target deadline")
    # JSON sanitizes optional absent metadata to null; required numeric values
    # were checked explicitly above.
    tables={k:json.loads(v.to_json(orient="records",double_precision=15))
            for k,v in (("player_fixture",f),("player_gameweek",forecasts["player_gameweek"]))}
    tables["team_fixture"]=forecasts["team_forecasts"]["team_probabilities"]
    return dict(metadata=dict(season=season,start_gameweek=gw,through_gameweek=38,
        review_gameweek=max(src["history_gws"]),target_deadline=src["deadline"],calculated_at=src["cutoff"],
        selected_math=PROFILE,provider_commit=source_commit,official_source_sha256=src["source_sha256"],
        excluded_red_card_matches=excluded,scope="fresh_draft_forecast_no_model_promotion",
        limitations=["Prior season initializes team strength only; player features use current season.",
                     "Matches with unavailable red-card timing excluded from team process fit.",
                     "No future availability or transfer claims."]),
        tables=tables,pending_fixtures=forecasts["team_forecasts"]["pending_fixtures"],
        review_player_outcomes=review,roster=roster,teams=boot["teams"])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--core-root",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--target-gw",type=int)
    a=p.parse_args()
    doc=run_live_pipeline(a.root,a.core_root,a.target_gw)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_bytes(canonical(doc))
    print(f"Calculated GW{doc['metadata']['start_gameweek']}–38: {len(doc['tables']['player_fixture'])} player fixtures and {len(doc['tables']['team_fixture'])} team fixtures.")


if __name__=="__main__":
    main()
