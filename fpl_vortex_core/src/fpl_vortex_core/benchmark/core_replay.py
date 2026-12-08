"""Read-only historical FDR replay with pinned, pre-deadline fixture evidence.

Replay is not an original prospective forecast or a model promotion input.
The league-level naive comparator is a sanity check, not the production incumbent.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
from collections import defaultdict
from datetime import timedelta
from pathlib import Path
from statistics import mean

from ..adapters.fdr import FdrResearchCandidate
from ..ingestion.point_in_time import instant
from .metrics import block_ci, brier, log_loss, rmse

ARCHIVE_SHA256 = "4a18831a1d109ef92b549223c6ef0f06776fa1d0d45b56460041104096d4b707"


def load_csv(folder, key, manifest):
    pin = manifest["files"][key]
    raw = (folder / (key + ".csv")).read_bytes()
    git_bytes = f"blob {len(raw)}\0".encode() + raw
    if hashlib.sha1(git_bytes).hexdigest() != pin["git_blob_sha"]:
        raise ValueError(f"Wrong historical Git blob: {key}")
    return instant(pin["committed_at"]), list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))


def integer(value):
    number = float(value)
    if not math.isfinite(number) or not number.is_integer() or number < 0:
        raise ValueError("Invalid nonnegative integral CSV value")
    return int(number)


def kickoff(value):
    # Provider CSV dates are UTC without a suffix. Matching independently dated
    # official outcomes below checks this interpretation without fixing times.
    if "T" not in value:
        raise ValueError("Invalid kickoff")
    if not any(c in value.split("T", 1)[1] for c in "+-Z"):
        value += "Z"
    return instant(value)


def snapshot_rows(rows, *, gameweek, observed, codes, history=False):
    out, seen = [], set()
    for row in rows:
        if row["tournament"] != "prem":
            continue
        if integer(row["gameweek"]) != gameweek:
            raise ValueError("Unexpected Premier League gameweek")
        fid = integer(row["fotmob_id"])
        if fid == 0 or fid in seen:
            raise ValueError("Missing or repeated fixture in captured round")
        seen.add(fid)
        home, away = codes[integer(row["home_team"])], codes[integer(row["away_team"])]
        utc = kickoff(row["kickoff_time"])
        if home == away:
            raise ValueError("Equal home/away IDs")
        record = dict(id=fid, event=gameweek, kickoff=utc.isoformat(), home=home, away=away,
                      fetched_at_utc=observed.isoformat(), available_at_utc=observed.isoformat(),
                      source_as_of_utc=None)
        if history:
            if row["finished"] != "True" or utc >= observed:
                raise ValueError("Available history is not completed")
            record.update(home_goals=integer(row["home_score"]), away_goals=integer(row["away_score"]))
            for side in ("home", "away"):
                value = row[side + "_expected_goals_xg"]
                xg = float(value) if value else None
                if xg is not None and (not math.isfinite(xg) or xg < 0):
                    raise ValueError("Invalid xG")
                record[side + "_xg"] = xg
            record["red_card"] = any(integer(row[key]) > 0 for key in ("home_red_cards", "away_red_cards"))
        elif (row["finished"] != "False" or utc <= observed or
              any(row[f] for f in ("home_score", "away_score", "home_expected_goals_xg", "away_expected_goals_xg"))):
            raise ValueError("Target schedule includes realised information or has already kicked off")
        out.append(record)
    if not out:
        raise ValueError(f"No usable fixtures for GW{gameweek}")
    return out


def eligible_training(records, observed, completion_hours):
    return [r for r in records if instant(r["available_at_utc"]) <= observed
            and instant(r["kickoff"]) + timedelta(hours=completion_hours) < observed]


def replay(root, raw_sources, official, manifest, *, candidate=None):
    if manifest["season"] != "2026-27" or manifest["source"] != "olbauday/FPL-Core-Insights":
        raise ValueError("Unexpected replay sources")
    raw = official.read_bytes()
    if hashlib.sha256(raw).hexdigest() != ARCHIVE_SHA256:
        raise ValueError("Incorrect separately pinned official settlement archive")
    archive = json.loads(gzip.decompress(raw))
    official_deadlines = {r["id"]: instant(r["deadline_time"]) for r in archive["bootstrap"]["events"]}
    official_teams = {r["code"]: r["id"] for r in archive["bootstrap"]["teams"]}
    team_version, team_rows = load_csv(raw_sources, "season-teams", manifest)
    codes = {integer(team["code"]): integer(team["id"]) for team in team_rows}
    teams = sorted(codes.values())
    if len(team_rows) != 20 or len(codes) != 20 or len(set(teams)) != 20:
        raise ValueError("Invalid season club map")
    outcome_time = instant(archive["source_snapshot_at"])
    final = defaultdict(dict)
    for f in archive["fixtures"]:
        if f["finished"] is not True:
            continue
        key = (f["team_h"], f["team_a"])
        if key in final[f["event"]]:
            raise ValueError("Duplicate official outcome")
        final[f["event"]][key] = f

    candidate = candidate or FdrResearchCandidate(root)
    hours = candidate.config["strength"]["completion_buffer_hours"]
    captured = []
    schedule = range(4, 15)
    for gw in range(1, 14):
        observed, rows = load_csv(raw_sources, f"settle-{gw}", manifest)
        captured.extend(snapshot_rows(rows, gameweek=gw, observed=observed, codes=codes, history=True))

    results, loss_rows = [], {m: {"goals": [], "cs": []} for m in ("raw_fdr", "venue_mean")}
    all_ids = set()
    fresh_rows = {m: {"goals": [], "cs": []} for m in loss_rows}
    blocks = []
    for gw in schedule:
        observed, rows = load_csv(raw_sources, f"pre-{gw}", manifest)
        deadline_version, published = load_csv(raw_sources, f"deadline-{gw}", manifest)
        matching = [row for row in published if integer(row["id"]) == gw]
        if len(matching) != 1 or deadline_version != observed or team_version > observed:
            raise ValueError("Deadline or season roster not proven available for fold")
        target = matching[0]
        if target["finished"] != "False" or target["data_checked"] != "False":
            raise ValueError("Finished target in pinned pre-deadline capture")
        deadline = instant(target["deadline_time"])
        if not observed < deadline < outcome_time:
            raise ValueError("Invalid cutoff ordering")
        schedule_rows = snapshot_rows(rows, gameweek=gw, observed=observed, codes=codes)
        if any(instant(f["kickoff"]) < deadline for f in schedule_rows):
            raise ValueError("Fixture starts before target deadline")
        hist = eligible_training([r for r in captured if r["event"] < gw], observed, hours)
        seen_history = {r["event"] for r in hist}
        fold = {"gameweek": gw, "available_at": observed.isoformat(), "deadline": deadline.isoformat(),
                "hours_before_deadline": round((deadline - observed).total_seconds() / 3600, 2),
                "training_fixtures": len(hist), "training_gameweeks": len(seen_history),
                "scheduled_fixtures": len(schedule_rows), "scored_fixtures": 0, "exclusions": []}
        results.append(fold)
        if len(seen_history) < 3:
            fold["exclusions"].append("fewer_than_three_available_training_gameweeks")
            continue
        observed_iso = observed.isoformat()
        forecasts = candidate.predict(
            {"evidence_class": "point_in_time", "observed_at": observed_iso, "effective_at": observed_iso,
             "payload": dict(season=manifest["season"], fdr_target_gameweek=gw, fdr_team_ids=teams,
                             fdr_history=[dict(r, season=manifest["season"]) for r in hist],
                             fdr_fixtures=[dict(r, deadline=deadline.isoformat()) for r in schedule_rows])}
        )
        by_key = {(x["fixture_id"], x["venue"]): x for x in forecasts}
        if len(by_key) != 2 * len(schedule_rows) or len(forecasts) != len(by_key):
            raise ValueError("Incomplete or duplicate fixture prediction")
        if official_deadlines.get(gw) != deadline or official_teams != codes:
            fold["exclusions"].append("deadline_or_roster_changed")
            continue
        goals = {side: mean(r[f"{side}_goals"] for r in hist) for side in ("home", "away")}
        before = len(loss_rows["raw_fdr"]["cs"])
        for f in schedule_rows:
            fid = f["id"]
            if fid in all_ids:
                raise ValueError("Duplicate forecast fixture across gameweeks")
            all_ids.add(fid)
            o = final[gw].get((f["home"], f["away"]))
            if o is None or instant(o["kickoff_time"]) != instant(f["kickoff"]):
                fold["exclusions"].append({"fixture_provider_id": fid, "reason": "opponent_or_kickoff_changed"})
                continue
            fold["scored_fixtures"] += 1
            for side, ts, other, os in (("home", "h", "away", "a"), ("away", "a", "home", "h")):
                a, cs = o[f"team_{ts}_score"], int(o[f"team_{os}_score"] == 0)
                forecast = by_key[fid, side[0].upper()]
                if forecast["team_id"] != f[side] or forecast["opponent_id"] != f[other]:
                    raise ValueError("Prediction side identity mismatch")
                for name, xg, p in (
                    ("raw_fdr", forecast["projected_goals"], forecast["cs_probability"]),
                    ("venue_mean", goals[side], math.exp(-goals[other])),
                ):
                    loss_rows[name]["goals"].append((xg, a))
                    loss_rows[name]["cs"].append((p, cs))
                    if deadline - observed <= timedelta(hours=48):
                        fresh_rows[name]["goals"].append((xg, a))
                        fresh_rows[name]["cs"].append((p, cs))
        paired = [log_loss([base]) - log_loss([raw])
                  for base, raw in zip(loss_rows["venue_mean"]["cs"][before:],
                                       loss_rows["raw_fdr"]["cs"][before:], strict=True)]
        if paired:
            blocks.append(paired)
    def calculate(cohort):
        return {name: dict(goal_rmse=rmse(rows["goals"]), cs_log_loss=log_loss(rows["cs"]),
                           cs_brier=brier(rows["cs"])) for name, rows in cohort.items()
                if rows["cs"]}
    metrics = calculate(loss_rows)
    return {"status": "research_only_replay", "promotion_allowed": False,
            "method": "fixed archived FDR strength vs expanding venue mean; scores from pinned official settlement",
            "snapshot_sha256": ARCHIVE_SHA256,
            "scored_gameweeks": sum(f["scored_fixtures"] > 0 for f in results),
            "scored_fixtures": sum(f["scored_fixtures"] for f in results),
            "metrics": metrics,
            "paired_cs_log_loss_gain_ci95_gameweek_blocks": list(block_ci(blocks)) if len(blocks) > 1 else None,
            "within_48h_sensitivity": {"scored_gameweeks": sum(f["scored_fixtures"] > 0 and
                    instant(f["deadline"]) - instant(f["available_at"]) <= timedelta(hours=48) for f in results),
                "scored_fixtures": len(fresh_rows["raw_fdr"]["cs"]) // 2, "metrics": calculate(fresh_rows)},
            "folds": results,
            "limitations": ["Retrospective evaluation of frozen code on strictly dated features.",
                            "Naive benchmark is not the existing production incumbent.",
                            "One-gameweek forecast horizon only; no model or config tuning.",
                            "Coverage varies because schedule changes are excluded. Source commit timestamps are used conservatively."]}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."))
    cli.add_argument("--source-dir", type=Path, required=True)
    cli.add_argument("--official", type=Path, required=True)
    args = cli.parse_args()
    manifest = json.loads((args.root / "historical_evidence/core_replay/source_manifest.json").read_bytes())
    print(json.dumps(replay(args.root, args.source_dir, args.official, manifest), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
