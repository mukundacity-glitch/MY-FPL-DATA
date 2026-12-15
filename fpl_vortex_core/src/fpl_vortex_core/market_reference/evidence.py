"""Immutable observed pre-deadline market estimates and paired selected forecasts.

The free fixture file is a periodic consensus, not a real-time bookmaker feed.
Its observed fetch time is evidence of availability; individual quote times are
unknown. Historical closing estimates remain separate, never used as pre-deadline
inputs. No paid odds calls or model changes.
"""
import csv
import gzip
import hashlib
import io
import json
from collections import defaultdict
from datetime import datetime, timezone
from math import isfinite, sqrt
from pathlib import Path
from statistics import mean
from zoneinfo import ZoneInfo
from .config import load
from .hub import normalise, download_closing
from .market_coverage import ALIASES
from .market_board import infer
from .odds import devig
from .temporal import Snapshots, canonical, instant, sha, validate_timing

URL="https://www.football-data.co.uk/fixtures.csv"
NAME="premier_league_predeadline_consensus"


def club_name(value):
    n=normalise(value)
    return "".join(c for c in ALIASES.get(n,n).casefold() if c.isalnum())


def capture(boot, fixtures, raw, observed):
    """Keep only exact scheduled PL identities observed strictly before deadline."""
    observed=instant(observed)
    teams={t["id"]:club_name(t["name"]) for t in boot["teams"]}
    if len(set(teams.values()))!=len(teams):
        raise ValueError("Ambiguous club aliases")
    deadlines={e["id"]:instant(e["deadline_time"]) for e in boot["events"]}
    season_year=min(deadlines.values()).year
    season=f"{season_year}-{(season_year+1)%100:02}"
    expected={}
    for f in fixtures:
        gw=f.get("event")
        if gw not in deadlines or f.get("started") or f.get("finished") or not f.get("kickoff_time"):
            continue
        kickoff=instant(f["kickoff_time"])
        if not observed<deadlines[gw]<=kickoff:
            continue
        key=(teams[f["team_h"]],teams[f["team_a"]],kickoff)
        if key in expected:
            raise ValueError("Duplicate scheduled market identity")
        expected[key]=f
    if not isinstance(raw,bytes) or not 0<len(raw)<=2_000_000:
        raise ValueError("Invalid fixture odds file")
    cfg=load()
    rows=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    columns=("Div","Date","Time","HomeTeam","AwayTeam","AvgH","AvgD","AvgA")
    if not set(columns)<=set(rows.fieldnames or []):
        raise ValueError("Upcoming odds CSV schema changed")
    hits=defaultdict(list)
    for row in rows:
        if row["Div"]!="E0":
            continue
        try:
            when=datetime.strptime(row["Date"]+" "+row["Time"],"%d/%m/%Y %H:%M").replace(tzinfo=ZoneInfo("Europe/London"))
        except ValueError:
            try:
                when=datetime.strptime(row["Date"]+" "+row["Time"],"%d/%m/%y %H:%M").replace(tzinfo=ZoneInfo("Europe/London"))
            except ValueError:
                continue
        f=expected.get((club_name(row["HomeTeam"]),club_name(row["AwayTeam"]),when))
        if f is not None:
            hits[f["id"]].append((f,row))
    matches=[]
    for fid, items in sorted(hits.items()):
        if len(items)!=1:
            continue
        f,row=items[0]
        try:
            prices=[float(row[k]) for k in ("AvgH","AvgD","AvgA")]
            if not all(isfinite(x) and x>1 for x in prices):
                continue
            totals=[float(row.get(k) or "nan") for k in ("Avg>2.5","Avg<2.5")]
            if all(isfinite(x) and x>1 for x in totals):
                prices+=totals
            probs=devig(prices[:3]).tolist()
            if len(prices)==5:
                probs+=[float(devig(prices[3:])[0])]
            fit=infer(dict(probabilities=probs,total_line=2.5 if len(probs)==4 else None),cfg["probability"],cfg["market"])
        except (ValueError,TypeError,OverflowError):
            continue
        if fit is None:
            continue
        matches.append(dict(fixture_id=fid,gameweek=f["event"],home=f["team_h"],away=f["team_a"],
            kickoff_utc=instant(f["kickoff_time"]).isoformat(),deadline_utc=deadlines[f["event"]].isoformat(),
            decimal_prices=prices,market_probabilities=probs,estimate=fit))
    return dict(season=season,source=URL,raw_sha256=sha(raw),quote_time_status="provider quote time unknown; observed availability only",matches=matches)


def archive(store, payload, observed):
    if not payload["matches"]:
        return None
    observed=instant(observed)
    if any(not observed<instant(r["deadline_utc"])<=instant(r["kickoff_utc"]) for r in payload["matches"]):
        raise ValueError("Cannot archive a post-deadline estimate")
    # Identical content retains the first observed receipt; no timestamp inflation.
    content_sha=sha(canonical(payload))
    for path in sorted((store.root/"observations").glob("*.json")):
        receipt=store.receipt(path.stem)
        if receipt["name"]==NAME and receipt["payload_sha256"]==content_sha:
            store.read(receipt)
            return dict(receipt,receipt_id=path.stem)
    return store.record(NAME,payload,URL,observed,observed)


def read_selected(root, season, deadlines):
    """Read the hub's own original frozen forecast archive; never reconstruct it."""
    out={}
    for path in sorted((Path(root)/"forecast_archive"/"selected"/season).glob("gw*.json.gz")):
        wrapper=json.loads(gzip.decompress(path.read_bytes()))
        p=wrapper["payload"]
        # Original evaluation serializer uses ASCII escaping, unlike temporal.canonical.
        encoded=json.dumps(p,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
        if hashlib.sha256(encoded).hexdigest()!=wrapper["sha256"]:
            raise ValueError("Selected forecast archive checksum mismatch")
        m=p["metadata"];gw=m["start_gameweek"]
        if (m["season"]!=season or path.name!=f"gw{gw:02}.json.gz" or gw not in deadlines
                or not instant(m["calculated_at"])<instant(m["target_deadline"])==deadlines[gw]):
            continue
        for row in p["fixtures"]:
            if row["gameweek"]!=gw:
                continue
            fid=row["fixture_id"]
            if fid in out:
                raise ValueError("Duplicate selected origin fixture")
            rates=[row[k] for k in ("model_lambda_home","model_lambda_away")]
            if not all(type(x) in (int,float) and isfinite(x) and x>=0 for x in rates):
                raise ValueError("Invalid selected goal forecast")
            out[fid]=dict(fixture_id=fid,gameweek=gw,home=row["home_team_id"],away=row["away_team_id"],
                          vortex_home=rates[0],vortex_away=rates[1],forecast_at=m["calculated_at"],
                          forecast_sha256=m["forecast_sha256"],archive_sha256=wrapper["sha256"])
    return out


def _pairs(selected, rows, *, closing):
    result=[]
    for r in rows:
        s=selected.get(r["fixture_id"])
        if s is None or any(s[k]!=r[k] for k in ("gameweek","home","away")):
            continue
        item=dict(s)
        if closing:
            item.update(market_home=r["home_market_xg"],market_away=r["away_market_xg"],
                        actual_home_xg=r["home_actual_xg"],actual_away_xg=r["away_actual_xg"])
        else:
            item.update(market_home=r["estimate"]["home_goals"],market_away=r["estimate"]["away_goals"],
                        market_observed_at=r["observed_at"],market_receipt_id=r["receipt_id"])
        item.update(home_vortex_minus_market=item["vortex_home"]-item["market_home"],
                    away_vortex_minus_market=item["vortex_away"]-item["market_away"])
        result.append(item)
    return result


def _errors(rows,key):
    errors=[r[key+"_"+s]-r["actual_"+s+"_xg"] for r in rows for s in ("home","away")]
    return dict(n=len(errors),mae=mean(abs(e) for e in errors),rmse=sqrt(mean(e*e for e in errors))) if errors else None


def report(boot, fixtures, season_market, store, selected_root, now):
    now=instant(now)
    season=season_market["metadata"]["season"]
    deadlines={e["id"]:instant(e["deadline_time"]) for e in boot["events"]}
    official={f["id"]:f for f in fixtures}
    selected=read_selected(selected_root,season,deadlines)
    archived={}
    receipts=0
    for path in sorted((store.root/"observations").glob("*.json")):
        rc=store.receipt(path.stem)
        if rc["name"]!=NAME:
            continue
        available=validate_timing(rc)
        if available>now or rc["availability_evidence"]!="observed_fetch" or rc["source"]!=URL:
            continue
        p=store.read(rc)
        if p["season"]!=season:
            continue
        receipts+=1
        for r in p["matches"]:
            f=official.get(r["fixture_id"])
            gw=r["gameweek"]
            if (not f or gw not in deadlines or f["event"]!=gw or f["team_h"]!=r["home"] or f["team_a"]!=r["away"]
                    or not f.get("kickoff_time") or instant(f["kickoff_time"])!=instant(r["kickoff_utc"])
                    or not available<instant(r["deadline_utc"])==deadlines[gw]<=instant(r["kickoff_utc"])):
                continue
            old=archived.get(r["fixture_id"])
            if old is None or available>instant(old["observed_at"]):
                archived[r["fixture_id"]]=dict(r,observed_at=available.isoformat(),receipt_id=path.stem)
    historical=_pairs(selected,season_market["matches"],closing=True)
    strict=_pairs(selected,list(archived.values()),closing=False)
    targets={f["id"] for f in fixtures if f.get("event") in deadlines and now<deadlines[f["event"]]
             and not f.get("started") and not f.get("finished") and f.get("kickoff_time")}
    next_gw=min((f["event"] for f in fixtures if f["id"] in targets),default=None)
    targets={f["id"] for f in fixtures if f["id"] in targets and f["event"]==next_gw}
    return dict(metadata=dict(schema_version="vortex-market-evidence-v1",season=season,generated_at=now.isoformat(),
        historical_closing_scope="paired original Vortex pre-deadline forecasts versus later pre-match closing consensus; unequal information times",
        strict_scope="both estimates observed before same official FPL deadline; not necessarily simultaneous",
        selected_archive_fixture_count=len(selected),historical_paired_fixture_count=len(historical),
        historical_market_fixture_count=len(season_market["matches"]),predeadline_paired_fixture_count=len(strict),
        archived_receipts=receipts,archived_fixture_count=len(archived),next_gameweek=next_gw,
        next_expected=len(targets),next_market_covered=len(targets & archived.keys()),model_promotion=False),
        closing_comparison=historical,closing_xg_errors={k:_errors(historical,k) for k in ("vortex","market")},
        predeadline_comparison=strict,predeadline_market=list(archived.values()))


def run(boot,fixtures,season_market,root,selected_root,*,loader=download_closing):
    store=Snapshots(Path(root)/"historical_data"/"market_odds")
    status="unavailable"
    try:
        raw=loader(URL)
        observed=datetime.now(timezone.utc)
        payload=capture(boot,fixtures,raw,observed)
        rc=archive(store,payload,observed)
        status="archived" if rc else "no eligible pre-deadline quotes"
    except (OSError,RuntimeError,ValueError) as exc:
        # A failed provider request cannot fabricate evidence or erase archive.
        status="unavailable: "+type(exc).__name__
    result=report(boot,fixtures,season_market,store,selected_root,datetime.now(timezone.utc))
    result["metadata"]["capture_status"]=status
    return result
