"""Capture official settled fixture marginals and pre-deadline standings evidence.

Read-only FPL API calls. No private manager credentials, no repository writes.
Standings are a bounded sample, not a full field or future manager trajectory.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import time
from evaluate_forecasts import official_get, season_of
from verify_forecast import stamp, require
from fpl_vortex_core.contracts.fpl_scoring import SEASON
from fpl_vortex_core.ingestion.settled_player_lines import fixture_lines

POSITIONS={1:"GK",2:"DEF",3:"MID",4:"FWD"}


def fixture_evidence(*, rules_version, load=official_get, now=None):
    require(bool(rules_version),"Explicit rules version required")
    boot,bhash=load("bootstrap-static/")
    require(season_of(boot)==SEASON,"Unsupported observed season")
    fixture_data,fhash=load("fixtures/")
    fixtures={r["id"]:r for r in fixture_data}
    require(len(fixtures)==len(fixture_data),"Duplicate official fixture")
    players={r["id"]:POSITIONS[r["element_type"]] for r in boot["elements"]}
    source={"bootstrap":bhash,"fixtures":fhash}
    rows=[]; skipped=0
    for event in boot["events"]:
        if not(event["finished"] is True and event["data_checked"] is True):continue
        gw=event["id"]
        require(stamp(event["deadline_time"])<(now or datetime.now(timezone.utc)),
                "Future settled event")
        require(all(f["finished"] is True for f in fixtures.values() if f["event"]==gw),
                "Unfinished fixture in settled event")
        live,digest=load(f"event/{gw}/live/")
        source[str(gw)]=digest
        captured=(now or datetime.now(timezone.utc)).isoformat()
        for p in live["elements"]:
            if p["id"] not in players:continue
            lines=list(fixture_lines(p["explain"],fixtures,gw))
            if sum(r["points"] for r in lines)!=p["stats"]["total_points"] or sum(
                    r["minutes"] for r in lines)!=p["stats"]["minutes"]:
                skipped+=1;continue
            for r in lines:
                if r["minutes"]==0 and r["points"]!=0:
                    skipped+=1;continue
                rows.append(dict(player_id=p["id"],fixture_id=r["fixture_id"],
                     position=players[p["id"]],minutes=r["minutes"],points=r["points"],
                     settled_at=captured))
    require(bool(rows),"No reconciled settled fixture evidence")
    require(len({(r["player_id"],r["fixture_id"]) for r in rows})==len(rows),
            "Duplicate historical fixture-player")
    return dict(season=SEASON,rules_version=rules_version,rows=rows,
                observed_at=(now or datetime.now(timezone.utc)).isoformat(),
                source_sha256=source,excluded_unreconciled=skipped,
                scope="official_current_season_observed_fixture_marginals")


def standings_evidence(*, overall_league_id, pages, load=official_get, pause=time.sleep):
    require(type(overall_league_id) is int and overall_league_id>0,"Invalid league")
    require(1<=len(pages)<=20 and len(set(pages))==len(pages)
            and all(type(p) is int and p>0 for p in pages),"Invalid bounded page request")
    boot,bhash=load("bootstrap-static/")
    require(season_of(boot)==SEASON,"Unsupported standings season")
    events=[r for r in boot["events"] if r["is_next"]]
    require(len(events)==1,"Ambiguous next GW")
    event=events[0]; deadline=stamp(event["deadline_time"])
    require(datetime.now(timezone.utc)<deadline,"Deadline passed")
    rows=[]; source={"bootstrap":bhash}
    for page in pages:
        data,digest=load(f"leagues-classic/{overall_league_id}/standings/?page_standings={page}")
        require(data["league"]["name"].strip().lower()=="overall","Not official Overall league")
        require(data["standings"]["page"]==page,"Incorrect standings page")
        source[str(page)]=digest
        for row in data["standings"]["results"]:
            require(all(type(row[k]) is int for k in ("entry","rank","total"))
                    and row["rank"]>0 and row["entry"]>0,"Invalid standings row")
            # Numeric entry ID is needed for prospective settlement. Keep this
            # file private; never store manager or team names or publish IDs.
            rows.append(dict(entry_id=row["entry"],rank=row["rank"],points=row["total"]))
        pause(.5)
    require(bool(rows) and len({r["entry_id"] for r in rows})==len(rows),
            "Duplicate or empty standings cohort")
    require(datetime.now(timezone.utc)<deadline,"Standings capture crossed deadline")
    return dict(season=SEASON,gameweek=event["id"],deadline=event["deadline_time"],
                captured_at=datetime.now(timezone.utc).isoformat(),source_sha256=source,
                pages=pages,rows=rows,scope="private_bounded_official_standings_sample",
                population_complete=False,future_trajectories_verified=False)


def write_private(path,obj):
    payload=json.dumps(obj,allow_nan=False,sort_keys=True,separators=(",",":")).encode()
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"wb") as f:f.write(payload)
    return hashlib.sha256(payload).hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    sub=p.add_subparsers(dest="kind",required=True)
    f=sub.add_parser("fixtures");f.add_argument("--rules-version",required=True)
    s=sub.add_parser("standings");s.add_argument("--overall-league-id",type=int,required=True)
    s.add_argument("--pages",nargs="+",type=int,required=True)
    a=p.parse_args()
    result=(fixture_evidence(rules_version=a.rules_version) if a.kind=="fixtures" else
            standings_evidence(overall_league_id=a.overall_league_id,pages=a.pages))
    print(json.dumps(dict(rows=len(result["rows"]),sha256=write_private(a.output,result),
                          scope=result["scope"])))
if __name__=="__main__":main()
