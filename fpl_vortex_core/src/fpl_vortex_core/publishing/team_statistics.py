"""Content-ready club observations; no synthetic fields or selected-model writes."""
from collections import defaultdict
import csv
import io
from datetime import timedelta
from hashlib import sha256
import json
from math import fsum, isfinite
from pathlib import Path
from urllib.error import URLError

from ..ingestion.official_team_feed import checked_response
from ..ingestion.point_in_time import instant
from ..ingestion.settled_player_lines import fixture_lines

XG_PATH="historical_data/team_xg/2026-27-gw01-14.json"
XG_SHA="fd8c245c0bd44dcdc2ee873c7d8ba3978fec5ee44ee60345ab6cc8277f35d17d"
HISTORY_AGE=timedelta(hours=24)
METRICS=("league_points","fpl_points","goals","goals_conceded","observed_xg","observed_xgc",
         "observed_xgd","clean_sheets","defcon_hits","defcon_hits_against")


def xg_rows(root, season, fixtures):
    """Read a pinned observed match-xG edition, not model projections."""
    if season!="2026-27":
        return {},None
    raw=(Path(root)/XG_PATH).read_bytes()
    if sha256(raw).hexdigest()!=XG_SHA:
        raise ValueError("Observed team xG archive checksum mismatch")
    doc=json.loads(raw)
    if doc["season"]!=season or doc["schema_version"]!="observed-team-xg-v1":
        raise ValueError("Observed team xG archive identity mismatch")
    out={}
    for x in doc["rows"]:
        fid=x["id"]
        if fid in out or fid not in fixtures:
            raise ValueError("Duplicate or unknown observed xG fixture")
        f=fixtures[fid]
        if not f["finished"] or any(x[k]!=f[k] for k in (
                "event","team_h","team_a","kickoff_time","team_h_score","team_a_score")):
            # A correction supersedes old enrichment. Do not use its xG with the changed fixture.
            continue
        h,a=x["home_xg"],x["away_xg"]
        if any(type(v) not in (float,int) or not isfinite(v) or not 0<=v<=20 for v in (h,a)):
            raise ValueError("Invalid observed team xG")
        out[fid]=(h,a)
    return out,{"provider":doc["provider"],"sha256":XG_SHA,"fixture_count":len(out),
                "source_tree":doc["source_tree"],"source_mode":"pinned_observations_not_a_live_xg_feed"}


def sides(fixture):
    out={}
    for stat in fixture["stats"]:
        for side in ("h","a"):
            for item in stat[side]:
                pid=item["element"]
                if type(pid) is not int or pid<1 or (pid in out and out[pid]!=side):
                    raise ValueError("Conflicting player side in official fixture statistics")
                out[pid]=side
    return out


def points_by_side(events, fixtures, *, history_load=None):
    """Use official match statistics for side, then targeted official history for any gaps."""
    status={fid:dict(h=0,a=0,h_dc=0,a_dc=0,complete=True) for fid in fixtures}
    direct={fid:sides(f) for fid,f in fixtures.items()}
    unresolved=defaultdict(list)
    for gw, event in events.items():
        for elem in event["elements"]:
            pid=elem["id"]
            for row in fixture_lines(elem["explain"],fixtures,gw):
                fid=row["fixture_id"]
                if not (row["points"] or row["dc_hit"]):
                    continue
                side=direct[fid].get(pid)
                if side is None:
                    unresolved[pid].append(row)
                else:
                    status[fid][side]+=row["points"]
                    status[fid][side+"_dc"]+=row["dc_hit"]
    received={}
    for pid, rows in sorted(unresolved.items()):
        if history_load is not None:
            route=f"element-summary/{pid}/"
            try:
                raw,_,_=checked_response(history_load,route,max_age=HISTORY_AGE)
            except (URLError,TimeoutError,ConnectionError,ValueError):
                raw=None
            if raw:
                found={}
                expected={r["fixture_id"]:r for r in rows}
                for h in json.loads(raw)["history"]:
                    fid=h["fixture"]
                    if fid not in expected:
                        continue
                    ref=expected[fid];f=fixtures[fid]
                    if fid in found:
                        raise ValueError("Duplicate official player history fixture")
                    if (h.get("element")!=pid or type(h["was_home"]) is not bool or h["round"]!=f["event"]
                            or instant(h["kickoff_time"])!=instant(f["kickoff_time"])
                            or h["opponent_team"]!=f["team_a" if h["was_home"] else "team_h"]
                            or h["minutes"]!=ref["minutes"] or h["total_points"]!=ref["points"]):
                        raise ValueError("Official player history does not reconcile to fixture")
                    side="h" if h["was_home"] else "a"
                    found[fid]=side
                    status[fid][side]+=ref["points"]
                    status[fid][side+"_dc"]+=ref["dc_hit"]
                received[str(pid)]=sha256(raw).hexdigest()
                rows=[r for r in rows if r["fixture_id"] not in found]
        for item in rows:
            status[item["fixture_id"]]["complete"]=False
    return status,{"players_requiring_official_history":len(unresolved),
                   "history_response_sha256":received,
                   "fixtures_with_unresolved_player_side":sorted(i for i,r in status.items() if not r["complete"])}


def cell(value, count, matches, *, rate=False, percent=False):
    """Machine values stay nullable; display values never blank."""
    if not matches:
        return {"value":None,"display":"No matches","covered":0,"matches":0}
    if count!=matches:
        return {"value":None,"display":f"Partial ({count}/{matches})" if count else "Not available",
                "covered":count,"matches":matches}
    if rate or percent:
        value=round(value/matches*(100 if percent else 1),6)
        display=f"{value:.1f}%" if percent else f"{value:.2f}"
    else:
        value=round(value,6) if isinstance(value,float) else value
        display=f"{value:.2f}" if isinstance(value,float) else str(value)
    return {"value":value,"display":display,"covered":count,"matches":matches}


def _form(row):
    return "W" if row["goals"]>row["goals_conceded"] else "L" if row["goals"]<row["goals_conceded"] else "D"


def build(root, boot, fixtures, events, stats, research, *, history_load=None):
    """Reuse the single V3 official capture that produced the player and fixture tables."""
    season=stats["metadata"]["season"]
    completed=set(stats["metadata"]["settled_gameweeks"])
    if set(events)!=completed:
        raise ValueError("Club statistics and player observations have different settlement")
    lookup={f["id"]:f for f in fixtures}
    settled={f["id"]:f for f in fixtures if f["event"] in completed}
    if any(not r["finished"] for r in settled.values()):
        raise ValueError("Club window includes an unfinished fixture")
    observed,xg_receipt=xg_rows(root,season,lookup)
    attrib,proof=points_by_side(events,settled,history_load=history_load)
    clubs={t["id"]:t for t in boot["teams"]}
    inputs=defaultdict(list)
    for fid,f in settled.items():
        for label,side,opp_index in (("home","h",1),("away","a",0)):
            opponent="a" if side=="h" else "h"
            goals,against=f[f"team_{side}_score"],f[f"team_{opponent}_score"]
            xg,xgc=(observed[fid][1-opp_index],observed[fid][opp_index]) if fid in observed else (None,None)
            pts=attrib[fid]
            row=dict(team_id=f["team_"+side],opponent_id=f["team_"+opponent],venue=label,
                     fixture_id=fid,gameweek=f["event"],kickoff=f["kickoff_time"],
                     goals=goals,goals_conceded=against,clean_sheets=int(against==0),
                     league_points=3 if goals>against else 1 if goals==against else 0,
                     observed_xg=xg,observed_xgc=xgc,observed_xgd=xg-xgc if xg is not None else None,
                     fpl_points=pts[side] if pts["complete"] else None,
                     defcon_hits=pts[side+"_dc"] if pts["complete"] else None,
                     defcon_hits_against=pts[opponent+"_dc"] if pts["complete"] else None)
            inputs[row["team_id"]].append(row)
    next_gw=research["metadata"]["start_gameweek"]
    fixed=defaultdict(list)
    for f in research["team_fixture_forecasts"]:
        if next_gw<=f["gameweek"]<next_gw+5:
            fixed[(f["team_id"],f["gameweek"])].append(f)
    pending=research["schedule"]["pending"]
    team_rows=[]
    for club,t in sorted(clubs.items()):
        matches=sorted(inputs[club],key=lambda r:(r["kickoff"],r["fixture_id"]))
        views={}
        for key in ("all","home","away"):
            selected=[r for r in matches if key=="all" or r["venue"]==key]
            n=len(selected); total={}; rates={}
            for metric in METRICS:
                vs=[r[metric] for r in selected if r[metric] is not None]
                summed=fsum(vs) if metric.startswith("observed_xg") else sum(vs)
                total[metric]=cell(summed,len(vs),n)
                rates[metric]=cell(summed,len(vs),n,rate=True,percent=metric=="clean_sheets")
            recent=selected[-5:]
            form_codes=list(map(_form,recent))
            form=" ".join(form_codes) or "No matches"
            last5=dict(played=len(recent),wins=form_codes.count("W"),draws=form_codes.count("D"),
                       losses=form_codes.count("L"),goals_for=sum(r["goals"] for r in recent),
                       goals_against=sum(r["goals_conceded"] for r in recent),
                       points=sum(r["league_points"] for r in recent),
                       clean_sheets=sum(r["clean_sheets"] for r in recent))
            views[key]=dict(matches_played=n,totals=total,per_match=rates,last_five=form,last_five_summary=last5)
        next_fixtures=[]
        for gw in range(next_gw,min(39,next_gw+5)):
            rows=fixed[club,gw]
            unknown=any(f["event"] in (None,gw) and club in (f["team_h"],f["team_a"]) for f in pending)
            labels=[f"{clubs[f['opponent_id']]['short_name']} ({f['venue']})" for f in sorted(rows,key=lambda x:x["kickoff_utc"])]
            next_fixtures.append(dict(gameweek=gw,fixtures=rows,display=" / ".join(labels+["Pending fixture"]*unknown)
                                      or "Blank GW",pending=unknown))
        team_rows.append(dict(team_id=club,name=t["name"],short_name=t["short_name"],badge_code=t["code"],
                              views=views,next_five_gameweeks=next_fixtures))
    return {"metadata":{"schema_version":"content-team-statistics-v1","season":season,
                        "settled_gameweeks":sorted(completed),"team_count":len(team_rows),
                        "generated_at":stats["metadata"].get("generated_at"),
                        "schedule_sha256":research["metadata"].get("schedule_sha256"),
                        "settled_fixture_count":len(settled),"observed_xg":xg_receipt,
                        "attribution":proof,"future_fixtures":"research_forecasts_not_observed",
                        "content_policy":"display strings are never blank; numerical nulls preserve missingness",
                        "production_release_enabled":False},
            "teams":team_rows}


def content_csv(doc):
    output=io.StringIO(newline="")
    fields=["team_id","short_name","name","venue","matches_played","last_five","next_fixtures"]
    fields += [f"{mode}_{key}" for mode in ("totals","per_match") for key in METRICS]
    writer=csv.DictWriter(output,fieldnames=fields)
    writer.writeheader()
    for club in doc["teams"]:
        next_fixtures=" | ".join(f"GW{g['gameweek']}: {g['display']}" for g in club["next_five_gameweeks"])
        for venue,view in club["views"].items():
            row=dict(team_id=club["team_id"],short_name=club["short_name"],name=club["name"],
                     venue=venue,matches_played=view["matches_played"],last_five=view["last_five"],
                     next_fixtures=next_fixtures or "Season complete")
            row.update({f"{mode}_{key}":view[mode][key]["display"]
                        for mode in ("totals","per_match") for key in METRICS})
            if any(v is None or v=="" for v in row.values()):
                raise ValueError("Club content has a blank field")
            writer.writerow(row)
    return output.getvalue().encode()
