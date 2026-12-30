"""Private single-fixture xMins scenario from verified live Vortex role inputs."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from dataclasses import asdict
import json
from pathlib import Path
import re

from ..ingestion.original_day3_feature_evidence import capture_role_inputs
from ..ingestion.point_in_time import instant
from ..player_math.minutes_distribution import bucket, estimate

MIN_HISTORY = 3
DECAY = .65
PRIOR_WEIGHT = .5


def build(source):
    if (source["stage"] != "OFFICIAL_DAY3_ROLE_INPUTS_ONLY"
            or not instant(source["cutoff"]) < instant(source["deadline"])
            or type(source["target_gw"]) is not int or not 1 <= source["target_gw"] <= 38):
        raise ValueError("Expected an admitted pre-deadline official role capture")
    required = {"bootstrap-static/","fixtures/"} | {f"event/{gw}/live/" for gw in source["history_gws"]}
    if (set(source["source_sha256"]) != required or not all(re.fullmatch(r"[0-9a-f]{64}",d)
            for d in source["source_sha256"].values())):
        raise ValueError("Incomplete official evidence hashes")
    fixtures, seen_fixtures = defaultdict(list), set()
    for f in source["target_fixtures"]:
        fid, home, away = f["id"], f["team_h"], f["team_a"]
        if any(type(i) is not int or i<1 for i in (fid,home,away)) or home==away or fid in seen_fixtures:
            raise ValueError("Invalid target fixture identity")
        seen_fixtures.add(fid)
        date = f["kickoff_time"]
        if date is not None and instant(date) <= instant(source["deadline"]):
            raise ValueError("Target kickoff is not after deadline")
        for club in (home,away):
            fixtures[club].append((fid,date))
    counts, totals, seen = [1.,1.,1.], [0.,24.,82.], set()
    rows=[]
    for item in source["rows"]:
        pid=item["player_id"]
        if type(pid) is not int or pid<1 or pid in seen:
            raise ValueError("Invalid/duplicate player identity")
        seen.add(pid)
        history=item["recent_fixture_minutes"]
        if history is not None and (not isinstance(history,list) or len(history)>6):
            raise ValueError("Invalid verified match history")
        for minutes in history or ():
            i=bucket(minutes); counts[i]+=1; totals[i]+=minutes
        rows.append((item,history))
    if sum(counts) <=3:
        raise ValueError("No usable league minutes history")
    prior=tuple(n/sum(counts) for n in counts)
    centers=tuple(t/n for t,n in zip(totals,counts))
    output=[]
    for item,history in rows:
        availability=item["availability"]
        candidates=fixtures[item["team_id"]]
        supported=len(candidates)==1 and candidates[0][1] is not None
        if not supported:
            status="blank_double_or_pending_fixture"
            prediction=None
        elif availability is None:
            status="unknown_availability"
            prediction=None
        elif availability != 0 and (history is None or len(history)<MIN_HISTORY):
            status="insufficient_recent_history"
            prediction=None
        else:
            status="research_estimate"
            prediction=estimate(history or (),prior_probabilities=prior,centers=centers,decay=DECAY,
                                prior_weight=PRIOR_WEIGHT,availability=availability)
        output.append({"player_id":item["player_id"],"team_id":item["team_id"],
            "fixture_id":candidates[0][0] if supported else None, "history_matches":len(history or ()),"status":status,"forecast":asdict(prediction) if prediction else None})
    return {"version":"vortex-minutes-challenger-1","scope":"private_research_single_fixture_not_a_gameweek_sum",
        "target_gameweek":source["target_gw"],"target_deadline":source["deadline"],"cutoff":source["cutoff"],
        "source_snapshot_id":source["snapshot_id"],"source_sha256":source["source_sha256"],
        "history_gameweeks":source["history_gws"],"counts":dict(Counter(row["status"] for row in output)),
        "status_note":"Uses existing official availability policy. This adjustment and pooled recent-match prior were not replayed point-in-time.",
        "selected_v3_changed":False,"production_release_enabled":False,"rows":output}


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--output",type=Path,required=True)
    args=cli.parse_args()
    data=build(capture_role_inputs(include_recent_minutes=True))
    with args.output.open("x") as dest:
        json.dump(data,dest,allow_nan=False,separators=(",",":"))
        dest.write("\n")
    print(json.dumps({k:v for k,v in data.items() if k not in ("rows","source_sha256")},indent=2))
