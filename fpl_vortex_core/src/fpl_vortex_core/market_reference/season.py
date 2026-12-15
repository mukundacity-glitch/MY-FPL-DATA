"""Season-wide historical closing-market analytics; reuse the copied FDR solver.

Closing prices are pre-match by provider definition, not authenticated historical
FPL-deadline snapshots. Actual scores identify fixtures only, never enter the fit.
This export is descriptive, not a live odds feed or a selected forecast.
"""
from collections import defaultdict
from datetime import datetime, timezone
from hashlib import sha256
from math import fsum, isfinite

from .config import load
from .hub import normalise, download_closing, SOURCE_COMMIT
from .market_comparison import closing_url, closing_rates
from .schedule import instant


def build(boot, fixtures, clubs, *, now=None, closing_load=None):
    now = now or datetime.now(timezone.utc)
    teams = boot["teams"]
    ids = {t["id"] for t in teams}
    if len(ids) != len(teams):
        raise ValueError("Duplicate club identity")
    settled = set(clubs["metadata"]["settled_gameweeks"])
    event_by_id = {e["id"]:e for e in boot["events"]}
    for gw in settled:
        e=event_by_id[gw]
        if e["finished"] is not True or e["data_checked"] is not True or instant(e["deadline_time"]) >= now:
            raise ValueError("Unsettled or future gameweek in historical market comparison")
    games = [g for g in fixtures if g.get("event") in settled]
    by_id = {}
    for g in games:
        fid = g["id"]
        if (fid in by_id or g["team_h"] not in ids or g["team_a"] not in ids
                or g["team_h"]==g["team_a"] or g["finished"] is not True
                or instant(g["kickoff_time"]) >= now
                or any(type(g[k]) is not int or g[k]<0 for k in ("team_h_score","team_a_score"))):
            raise ValueError("Invalid settled fixture")
        by_id[fid]=g
    actual={}
    for r in clubs["match_observations"]:
        if r["settlement"]!="settled":
            continue
        fid=r["fixture_id"]
        if fid in actual or fid not in by_id:
            raise ValueError("Duplicate or unexpected observed fixture")
        g=by_id[fid]
        if (r["gameweek"]!=g["event"] or r["home_team_id"]!=g["team_h"] or r["away_team_id"]!=g["team_a"]
            or instant(r["kickoff_utc"])!=instant(g["kickoff_time"]) or r["home_goals"]!=g["team_h_score"]
            or r["away_goals"]!=g["team_a_score"]):
            raise ValueError("Observed fixture conflicts with official identity")
        if r["provider_confirmed"] is True:
            if not all(type(r[k]) in (int,float) and isfinite(r[k]) and r[k]>=0 for k in ("home_xg","away_xg")):
                raise ValueError("Invalid observed xG")
            actual[fid]=r
        else:
            actual[fid]=None
    url=closing_url(boot["events"])
    raw=None
    status="not_requested"
    if games:
        try:
            raw=(closing_load or download_closing)(url)
            if not isinstance(raw,bytes) or not 0<len(raw)<=2_000_000:
                raise ValueError("Invalid closing archive")
            status="received"
        except (OSError,RuntimeError,ValueError):
            raw=None;status="unavailable"
    rates=closing_rates(raw,teams,games,load(),normalise) if raw else {}
    matches=[]
    sides=defaultdict(list)
    expected=defaultdict(int)
    for fid,g in sorted(by_id.items(),key=lambda x:(x[1]["event"],x[0])):
        h,a=g["team_h"],g["team_a"]
        expected[h]+=1;expected[a]+=1
        r=actual.get(fid);m=rates.get(fid)
        if not r or not m:
            continue
        hx,ax=r["home_xg"],r["away_xg"]
        mh,ma=m["home_goals"],m["away_goals"]
        hd,ad=hx-mh,ax-ma
        matches.append(dict(fixture_id=fid,gameweek=g["event"],kickoff_utc=r["kickoff_utc"],
            home=h,away=a,home_actual_xg=hx,away_actual_xg=ax,home_market_xg=mh,away_market_xg=ma,
            home_attack_delta=hd,away_attack_delta=ad,home_defence_delta=-ad,away_defence_delta=-hd,
            fit_loss=m["fit_loss"],method=m["method"],total_line=m["total_line"]))
        sides[h].append((hx,ax,mh,ma))
        sides[a].append((ax,hx,ma,mh))
    complete=bool(games) and len(matches)==len(games)
    results=[]
    for t in teams:
        tid=t["id"];v=sides[tid];n=len(v)
        # Publish only complete per-team coverage, and explicit league status.
        values=[fsum(x[i] for x in v) for i in range(4)] if n and n==expected[tid] else [None]*4
        xg,xgc,mxg,mxgc=values
        row=dict(team_id=tid,name=t["name"],expected_matches=expected[tid],covered_matches=n)
        for k,val in zip(("observed_xg","observed_xgc","market_xg","market_xgc"),values):
            row[k+"_total"]=val
            row[k+"_per_match"]=val/n if val is not None else None
        row.update(attack_vs_market_total=xg-mxg if xg is not None else None,
                   defence_vs_market_total=mxgc-xgc if xgc is not None else None,
                   attack_vs_market_per_match=(xg-mxg)/n if xg is not None else None,
                   defence_vs_market_per_match=(mxgc-xgc)/n if xgc is not None else None)
        results.append(row)
    return dict(metadata=dict(schema_version="season-market-comparison-v1",
        season=clubs["metadata"]["season"],generated_at=now.isoformat(),
        gameweeks=sorted(settled),source_status="complete" if complete else "partial" if matches else "unavailable",
        expected_fixture_count=len(games),covered_fixture_count=len(matches),
        observed_fixture_count=sum(r is not None for r in actual.values()),
        market_fixture_count=len(rates),missing_fixture_ids=sorted(set(by_id)-{r["fixture_id"] for r in matches}),
        market_source="Football-Data.co.uk documented closing consensus",
        closing_url=url,closing_sha256=sha256(raw).hexdigest() if raw else None,closing_status=status,
        quote_timestamp_status="not individually timestamped; not verified as available before FPL deadline",
        observed_source_tree=clubs["metadata"]["observed_xg"]["source_tree"],
        observed_source_file_hashes=clubs["metadata"]["observed_xg"]["source_files_sha256"],
        math_source_commit=SOURCE_COMMIT,units="goals and xG; positive deltas favourable",
        selected_forecast_changed=False),teams=results,matches=matches)
