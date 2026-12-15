"""Content-ready club observations; no synthetic fields or selected-model writes."""
from collections import defaultdict
import csv
import io
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from math import fsum, isfinite
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen
import re
import os
import subprocess
from tempfile import TemporaryDirectory

from ..ingestion.official_team_feed import checked_response
from ..ingestion.point_in_time import instant
from ..ingestion.settled_player_lines import fixture_lines

XG_REPOSITORY = "olbauday/FPL-Core-Insights"
HISTORY_AGE=timedelta(hours=24)
METRICS=("league_points","fpl_points","goals","goals_conceded","observed_xg","observed_xgc",
         "observed_xgd","clean_sheets","defcon_hits","defcon_hits_against")


def _public_xg_head():
    """Resolve the same public branch through Git when GitHub REST is unavailable."""
    url = f"https://github.com/{XG_REPOSITORY}.git"
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    try:
        with TemporaryDirectory(prefix="vortex-public-ref-") as work:
            output = subprocess.check_output(
                ["git", "-c", "credential.helper=", "-c", "http.extraHeader=",
                 "ls-remote", "--refs", url, "refs/heads/main"],
                cwd=work, env=env, timeout=20, stderr=subprocess.DEVNULL, text=True)
    except (OSError, subprocess.SubprocessError) as error:
        raise ConnectionError("Public xG provider branch resolution unavailable") from error
    match = re.fullmatch(r"([0-9a-f]{40})\trefs/heads/main\n?", output)
    if not match:
        raise ValueError("Unexpected public xG branch identity")
    return match.group(1)


def _xg_fetch(url):
    """Read public evidence only; no paid API or credentials."""
    request = Request(url, headers={"User-Agent": "FPL-VORTEX-observed-xg/1.0"})
    try:
        with urlopen(request, timeout=20) as response:
            return response.read(8_000_001)
    except (URLError, TimeoutError, ConnectionError):
        if url != f"https://api.github.com/repos/{XG_REPOSITORY}/commits/main":
            raise
        # GitHub REST access can be rate limited on shared hosted runners.
        # Resolve the current public ref instead, never a stale pinned edition.
        return json.dumps({"sha": _public_xg_head()}).encode()


def xg_rows(root, season, fixtures, teams, *, load=None):
    """Fetch one immutable provider edition, matching only official settled fixtures.

    Historical archives remain intact for reproducibility, never as a live fallback.
    Missing observations stay null. Provider transport failures cannot block official player data.
    """
    load = load or _xg_fetch
    year = int(season.split("-")[0])
    if season != f"{year}-{(year+1)%100:02}":
        raise ValueError("Invalid season for observed xG")
    codes = {t["id"]: t["code"] for t in teams}
    if len(codes) != len(teams) or len(set(codes.values())) != len(codes):
        raise ValueError("Duplicate official team identity")
    grouped = defaultdict(list)
    for fid, fixture in fixtures.items():
        if (fixture["id"] != fid or fixture["event"] is None or
                not (fixture["finished"] is True or fixture.get("finished_provisional") is True) or
                any(type(fixture[k]) is not int or fixture[k] < 0 for k in ("team_h_score","team_a_score"))):
            raise ValueError("Non-completed or inconsistent observed fixture")
        grouped[fixture["event"]].append(fixture)
    receipt = {"provider": "FPL-Core-Insights match xG", "source_mode": "live_immutable_provider_edition",
               "fixture_count": 0, "expected_fixture_count": len(fixtures),
               "source_files_sha256": {}, "missing_fixture_ids": [], "source_tree": None,
               "provider_stats_incomplete_fixture_ids": [], "unavailable_gameweeks": [],
               "source_status": "complete", "non_penalty_pairs": {}}
    if not grouped:
        return {}, receipt
    try:
        commit = json.loads(load(f"https://api.github.com/repos/{XG_REPOSITORY}/commits/main"))["sha"]
    except (URLError, TimeoutError, ConnectionError):
        receipt["source_status"] = "provider_unavailable"
        receipt["missing_fixture_ids"] = sorted(fixtures)
        receipt["unavailable_gameweeks"] = sorted(grouped)
        return {}, receipt
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Invalid upstream commit")
    receipt["source_tree"] = commit
    base = f"https://raw.githubusercontent.com/{XG_REPOSITORY}/{commit}/data/{year}-{year+1}/By%20Gameweek"
    out = {}
    for gw, games in sorted(grouped.items()):
        try:
            raw = load(f"{base}/GW{gw}/fixtures.csv")
        except (URLError, TimeoutError, ConnectionError):
            # Never substitute a stale edition or projected goals for missing observations.
            receipt["unavailable_gameweeks"].append(gw)
            continue
        if len(raw) > 8_000_000:
            raise ValueError("Observed xG response exceeds expected size")
        receipt["source_files_sha256"][f"GW{gw}"] = sha256(raw).hexdigest()
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
        required = {"gameweek","kickoff_time","home_team","away_team","home_score","away_score",
                    "finished","stats_processed","home_expected_goals_xg","away_expected_goals_xg","tournament"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("Observed xG source schema changed")
        index = defaultdict(list)
        for row in reader:
            if row["tournament"] != "prem":
                continue
            home, away = float(row["home_team"]), float(row["away_team"])
            if not home.is_integer() or not away.is_integer() or int(row["gameweek"]) != gw:
                raise ValueError("Invalid upstream fixture identity")
            kickoff = datetime.fromisoformat(row["kickoff_time"].replace("Z", "+00:00"))
            if kickoff.tzinfo is None:
                # The provider CSV uses naive UTC; official FPL uses explicit UTC.
                kickoff = kickoff.replace(tzinfo=timezone.utc)
            key = (int(home), int(away), kickoff.astimezone(timezone.utc))
            index[key].append(row)
        for f in games:
            key = (codes[f["team_h"]], codes[f["team_a"]], instant(f["kickoff_time"]))
            candidates = index.get(key, [])
            if len(candidates) > 1:
                raise ValueError("Ambiguous observed xG fixture")
            if not candidates:
                continue
            row = candidates[0]
            if row["finished"].lower() != "true":
                continue
            if (float(row["home_score"]), float(row["away_score"])) != (f["team_h_score"], f["team_a_score"]):
                continue
            if not row["home_expected_goals_xg"].strip() or not row["away_expected_goals_xg"].strip():
                continue
            h, a = float(row["home_expected_goals_xg"]), float(row["away_expected_goals_xg"])
            if any(not isfinite(v) or not 0 <= v <= 20 for v in (h,a)):
                raise ValueError("Invalid observed team xG")
            # stats_processed refers to the broader provider record. Explicit valid
            # xG fields may exist even when other statistics are incomplete.
            if row["stats_processed"].lower() != "true":
                if h == 0 and a == 0:
                    continue  # an unprocessed all-zero pair is ambiguous
                receipt["provider_stats_incomplete_fixture_ids"].append(f["id"])
            out[f["id"]] = (h,a)
            # The provider exposes separate total and non-penalty xG fields.
            # Missing splits do not invalidate an otherwise verified total.
            try:
                hn,an = (float(row[k]) for k in ("home_non_penalty_xg","away_non_penalty_xg"))
            except (KeyError, TypeError, ValueError):
                continue
            if all(isfinite(n) and 0 <= n <= x + 1e-9 for n,x in ((hn,h),(an,a))):
                receipt["non_penalty_pairs"][f["id"]] = (min(hn,h),min(an,a))
    receipt["fixture_count"] = len(out)
    receipt["missing_fixture_ids"] = sorted(set(fixtures) - set(out))
    receipt["provider_stats_incomplete_fixture_ids"].sort()
    if receipt["missing_fixture_ids"]:
        receipt["source_status"] = "partial" if out else "unavailable"
    return out, receipt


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
    # A provider-confirmed completed match may be available before FPL settles
    # the whole round. Keep this evidence separate from official settled totals.
    eligible = {fid:f for fid,f in lookup.items() if f["event"] is not None
                and (f["finished"] is True or f.get("finished_provisional") is True)
                and all(type(f[k]) is int and f[k] >= 0 for k in ("team_h_score","team_a_score"))
                and f["kickoff_time"] is not None}
    if not set(settled).issubset(eligible):
        raise ValueError("Settled fixture is missing a valid result")
    observed,match_receipt=xg_rows(root,season,eligible,boot["teams"])
    non_penalty = match_receipt.pop("non_penalty_pairs", {})
    match_receipt["non_penalty_fixture_count"] = len(non_penalty)
    match_receipt["missing_non_penalty_fixture_ids"] = sorted(set(eligible)-set(non_penalty))
    match_rows = []
    for fid,f in sorted(eligible.items(),key=lambda item:(item[1]["kickoff_time"],item[0])):
        h,a = observed.get(fid,(None,None))
        hn,an = non_penalty.get(fid,(None,None))
        match_rows.append(dict(fixture_id=fid,gameweek=f["event"],kickoff_utc=f["kickoff_time"],
                               home_team_id=f["team_h"],away_team_id=f["team_a"],
                               home_goals=f["team_h_score"],away_goals=f["team_a_score"],
                               home_xg=h,away_xg=a,home_npxg=hn,away_npxg=an,
                               home_penalty_xg=h-hn if hn is not None else None,
                               away_penalty_xg=a-an if an is not None else None,
                               settlement="settled" if fid in settled else "awaiting_official_settlement",
                               provider_confirmed=fid in observed))
    settled_observed = set(settled) & set(observed)
    settled_missing = sorted(set(settled) - settled_observed)
    xg_receipt = dict(match_receipt, fixture_count=len(settled_observed),
                      expected_fixture_count=len(settled), missing_fixture_ids=settled_missing,
                      non_penalty_fixture_count=len(set(settled)&set(non_penalty)),
                      missing_non_penalty_fixture_ids=sorted(set(settled)-set(non_penalty)),
                      provider_stats_incomplete_fixture_ids=[fid for fid in
                          match_receipt.get("provider_stats_incomplete_fixture_ids",[]) if fid in settled],
                      unavailable_gameweeks=[gw for gw in match_receipt.get("unavailable_gameweeks",[])
                                              if gw in completed],
                      source_status=("complete" if not settled_missing else "partial" if settled_observed else
                                     "provider_unavailable" if match_receipt.get("source_status")=="provider_unavailable"
                                     else "unavailable"))
    match_receipt = dict(match_receipt,scope="completed_match_evidence_separate_from_settled_fpl_totals",
                         settled_observed_count=len(settled_observed),
                         awaiting_settlement_observed_count=len(set(observed)-set(settled)))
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
                        "match_observations":match_receipt,
                        "attribution":proof,"future_fixtures":"research_forecasts_not_observed",
                        "content_policy":"display strings are never blank; numerical nulls preserve missingness",
                        "production_release_enabled":False},
            "teams":team_rows,"match_observations":match_rows}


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
