"""Isolated prospective decision evaluation; no production promotion or fitting."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import gzip
import json
import math
from pathlib import Path
import random
import tempfile

from evaluate_forecasts import (canonical, digest, official_get, packed, season_of,
                                unique, unpack, write_atomic)
from verify_forecast import stamp, validate

K=5
MINUTES=60
OWNERSHIP=10
DRAWS=4000
VERSION="vortex-decision-research-v1"
def finite(v):
    return type(v) in (int,float) and math.isfinite(v)
def number(v):
    try:
        v=float(v)
        return v if math.isfinite(v) else None
    except (ValueError,TypeError):
        return None

def rank(rows, field):
    return sorted((r for r in rows if finite(r.get(field))),
                  key=lambda r:(-r[field],-r["xmins"],r["player_id"]))
def cohort(rows):
    return [r for r in rows if r["status"]=="a" and r["coverage"]=="complete"
            and r["fixture_count"]>0 and finite(r["xpts"])
            and finite(r["xmins"]) and r["xmins"]>=MINUTES]
def differential(rows):
    return [r for r in cohort(rows) if finite(r["ownership"]) and 0<=r["ownership"]<OWNERSHIP]

def capture(doc, receipt, boot, captured):
    m=doc["metadata"]
    gw=receipt["start_gameweek"]
    future=[e for e in boot["events"] if stamp(e["deadline_time"])>captured]
    if not future or season_of(boot)!=receipt["season"]:
        raise ValueError("No matching upcoming official season")
    target=min(future,key=lambda e:stamp(e["deadline_time"]))
    if target["id"]!=gw or stamp(target["deadline_time"])!=stamp(receipt["target_deadline"]):
        raise ValueError("Official deadline changed")
    if not stamp(receipt["calculated_at"])<=captured<stamp(receipt["target_deadline"]):
        raise ValueError("Capture outside pre-deadline window")
    roster=unique(doc["roster"],("player_id",))
    official=unique(boot["elements"],("id",))
    if set(roster)!=set(official):
        raise ValueError("Official roster changed since forecast")
    rows=[]
    for w in doc["tables"]["player_gameweek"]:
        if w["gameweek"]!=gw:
            continue
        pid=w["player_id"]; r=roster[(pid,)]; o=official[(pid,)]
        if (r["player_code"],r["team_id"])!=(o["code"],o["team"]) or w["team_id"]!=r["team_id"]:
            raise ValueError("Player identity changed since forecast")
        rows.append(dict(player_id=pid,player_code=r["player_code"],team_id=r["team_id"],
                         position=r["position"],name=r["player_name"],price=r["price"],
                         ownership=r["ownership_percent"],status=r["status"],
                         coverage=w["coverage"],fixture_count=w["fixture_count"],
                         xpts=w["analytical_xpts"],xmins=w["expected_minutes"],
                         official_ep_next=number(o.get("ep_next")),form=number(o.get("form")),
                         ppg=number(o.get("points_per_game"))))
    unique(rows,("player_id",))
    fixtures=[{k:f[k] for k in ("fixture_id","gameweek","home_team_id","away_team_id",
                     "model_lambda_home","model_lambda_away","home_clean_sheet_probability",
                     "away_clean_sheet_probability","home_win_probability","draw_probability",
                     "away_win_probability")} for f in doc["tables"]["team_fixture"] if f["gameweek"]==gw]
    return dict(version=VERSION,season=receipt["season"],gameweek=gw,
                deadline=receipt["target_deadline"],forecast_at=receipt["calculated_at"],
                captured_at=captured.isoformat(),forecast_sha256=receipt["forecast_sha256"],
                engine_commit=receipt["engine_commit"],selected_math=m["selected_math"],
                players=rows,fixtures=fixtures,scope="research_only",
                production_release_enabled=False)

def freeze(root,p):
    path=root/"forecast_archive"/"decision_research"/p["season"]/f'gw{p["gameweek"]:02}.json.gz'
    if path.exists():
        old=unpack(path)["payload"]
        if (old["season"],old["gameweek"],old["deadline"])!=(p["season"],p["gameweek"],p["deadline"]):
            raise ValueError("Archive identity changed")
        if stamp(old["captured_at"])>=stamp(p["captured_at"]):
            return path
    if stamp(p["captured_at"])>=stamp(p["deadline"]):
        raise ValueError("Post-deadline archive")
    write_atomic(path,packed(p))
    return path

def matched_random(picks, pool, actual, seed):
    """Same position mix and eligible universe; sample without replacement."""
    counts=Counter(r["position"] for r in picks)
    groups={pos:sorted(r["player_id"] for r in pool if r["position"]==pos) for pos in counts}
    if any(len(groups[pos])<n for pos,n in counts.items()):
        raise ValueError("Insufficient matched random pool")
    model=sum(actual[r["player_id"]] for r in picks)
    expected=math.fsum(n*math.fsum(actual[pid] for pid in groups[pos])/len(groups[pos])
                      for pos,n in counts.items())
    rng=random.Random(seed)
    wins=ties=0
    for _ in range(DRAWS):
        value=sum(actual[pid] for pos,n in sorted(counts.items()) for pid in rng.sample(groups[pos],n))
        wins+=model>value
        ties+=model==value
    return dict(actual_points=model,random_expected_points=expected,
                gain_points=model-expected,beat_random_mean=model>expected,
                random_draw_win_fraction=wins/DRAWS,random_draw_tie_fraction=ties/DRAWS,
                random_draws=DRAWS)

def score(p, outcome):
    s=outcome["payload"]
    if (p["season"],p["gameweek"])!=(s["season"],s["gameweek"]) or stamp(p["deadline"])!=stamp(s["deadline"]):
        raise ValueError("Settlement identity mismatch")
    if not stamp(p["forecast_at"])<=stamp(p["captured_at"])<stamp(p["deadline"])<stamp(s["settled_at"]):
        raise ValueError("Invalid evaluation chronology")
    pool=differential(p["players"])
    eligible=cohort(p["players"])
    forecast={(f["fixture_id"],f["home_team_id"],f["away_team_id"]) for f in p["fixtures"]}
    settled={(f["id"],f["team_h"],f["team_a"]) for f in s["fixtures"]}
    actual={k[0]:r for k,r in unique(s["players"],("player_id",)).items()}
    report=dict(version=VERSION,season=p["season"],gameweek=p["gameweek"],
                forecast_sha256=p["forecast_sha256"],settlement_sha256=outcome["sha256"],
                selected_math=p["selected_math"],eligible_players=len(eligible),
                differential_pool=len(pool),promotion_allowed=False)
    # Never select a different player because a target outcome is missing.
    if forecast!=settled or len(pool)<K or not eligible or any(r["player_id"] not in actual for r in eligible):
        return dict(report,status="unscorable",reason="changed_schedule_or_incomplete_outcomes_or_small_pool")
    clubs=defaultdict(set)
    for fid,h,a in forecast:
        clubs[h].add(fid);clubs[a].add(fid)
    for r in eligible:
        a=actual[r["player_id"]]
        if not set(a["fixture_ids"])<=clubs[r["team_id"]] or len(clubs[r["team_id"]])!=r["fixture_count"]:
            return dict(report,status="unscorable",reason="changed_player_fixture_identity")
    points={pid:r["total_points"] for pid,r in actual.items()}
    if any(type(v) is not int for v in points.values()):
        raise ValueError("Invalid official points")
    picks=rank(pool,"xpts")[:K]
    comparison=matched_random(picks,pool,points,int(p["forecast_sha256"][:16],16))
    baselines={}
    for name in ("official_ep_next","form","ppg"):
        # Same pool; no silently missing baseline input.
        if all(finite(r.get(name)) for r in pool):
            ranked=rank(pool,name)[:K]
            baselines[name]=dict(points=sum(points[r["player_id"]] for r in ranked),
                                 picks=[r["player_id"] for r in ranked])
        else:
            baselines[name]=None
    captain=rank(eligible,"xpts")[0]
    cap=dict(player_id=captain["player_id"],actual_points=points[captain["player_id"]])
    for name in ("official_ep_next","form","ppg"):
        cap[name]=points[rank(eligible,name)[0]["player_id"]] if all(finite(r.get(name)) for r in eligible) else None
    return dict(report,status="settled",picks=[dict(player_id=r["player_id"],xpts=r["xpts"],
                ownership=r["ownership"],actual_points=points[r["player_id"]]) for r in picks],
                differential=comparison,baselines=baselines,captaincy=cap)

def summary(reports):
    groups=defaultdict(list)
    for r in reports:
        if r["status"]=="settled":
            groups[digest(canonical(r["selected_math"]))].append(r)
    versions={}
    for model,rows in sorted(groups.items()):
        n=len(rows); model_points=sum(r["differential"]["actual_points"] for r in rows)
        random_points=math.fsum(r["differential"]["random_expected_points"] for r in rows)
        wins=sum(r["differential"]["beat_random_mean"] for r in rows)
        rate=wins/n
        z=1.959963984540054
        middle=(rate+z*z/(2*n))/(1+z*z/n)
        half=z*math.sqrt(rate*(1-rate)/n+z*z/(4*n*n))/(1+z*z/n)
        versions[model]=dict(gameweeks=n,model_points=model_points,random_expected_points=random_points,
            uplift_percent=100*(model_points-random_points)/random_points if random_points>0 else None,
            weekly_win_rate=rate,weekly_win_rate_wilson_95=[max(0,middle-half),min(1,middle+half)],
            mean_random_draw_win_fraction=math.fsum(r["differential"]["random_draw_win_fraction"] for r in rows)/n,
            note="Wilson interval is descriptive; weeks can be dependent")
    return dict(version=VERSION,scope="prospective_research_only",promotion_allowed=False,
                settled_gameweeks=sum(r["status"]=="settled" for r in reports),
                unscorable_gameweeks=sum(r["status"]!="settled" for r in reports),versions=versions)

def run(root, *, load=official_get, now=None):
    root=Path(root)
    src=root/"exports"/"topic3_current"
    with tempfile.TemporaryDirectory() as tmp:
        edition=Path(tmp)
        (edition/"current-predictions.json").write_bytes(gzip.decompress((src/"current-predictions.json.gz").read_bytes()))
        (edition/"receipt.json").write_bytes((src/"receipt.json").read_bytes())
        boot,boot_hash=load("bootstrap-static/")
        captured=now or datetime.now(timezone.utc)
        receipt=validate(edition,now=captured)
        doc=json.loads((edition/"current-predictions.json").read_bytes())
        p=capture(doc,receipt,boot,captured)
        p["official_baseline_snapshot_sha256"]=boot_hash
    path=freeze(root,p)
    folder=root/"reports"/"decision_research"/p["season"]
    reports=[]
    for archived in sorted(path.parent.glob("gw*.json.gz")):
        a=unpack(archived)
        data=a["payload"]
        settle=root/"forecast_archive"/"settlements"/p["season"]/archived.name
        if not settle.exists() or stamp(data["deadline"])>=captured:
            continue
        result=score(data,unpack(settle))
        result["archive_sha256"]=a["sha256"]
        out=folder/(archived.name.removesuffix(".json.gz")+".json")
        if out.exists() and json.loads(out.read_bytes())!=result:
            raise ValueError("Scored decision archive changed")
        write_atomic(out,canonical(result)+b"\n")
        reports.append(result)
    result=summary(reports)
    write_atomic(folder/"summary.json",canonical(result)+b"\n")
    # Durable analysis export, generated from exactly the same verified forecast.
    current=dict(version=VERSION,season=p["season"],gameweek=p["gameweek"],forecast_at=p["forecast_at"],
                 deadline=p["deadline"],forecast_sha256=p["forecast_sha256"],
                 engine_commit=p["engine_commit"],scope="research_only",promotion_allowed=False,
                 team_fixtures=p["fixtures"],top_players=rank(cohort(p["players"]),"xpts")[:20],
                 differentials=rank(differential(p["players"]),"xpts")[:K],
                 external_comparison=None,external_comparison_reason="No independently validated current Opta feed")
    write_atomic(root/"exports"/"decision_research"/"latest.json",canonical(current)+b"\n")
    return result

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=Path("."))
    print(json.dumps(run(parser.parse_args().root),sort_keys=True))
