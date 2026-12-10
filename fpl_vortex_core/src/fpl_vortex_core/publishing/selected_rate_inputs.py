"""Original current-season player rates from a pinned FPL Core data checkout.

Only the observed matching current-season rate scope is exercised. This is
private model-input evidence, not a claim of full live model equivalence.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
from math import isfinite
from pathlib import Path
import re
import subprocess
import tempfile

from ..adapters.day3_player_rates import player_rates
from ..benchmark.fdr_cycle import canonical
from ..ingestion.point_in_time import instant
from . import v3_input_bundle

PIN = "4436a0e074901c5fa0fa663c03da85f541afeb47"


def integer(value):
    x = float(value)
    if not isfinite(x) or not x.is_integer():
        raise ValueError("Invalid integer source field")
    return int(x)


def stamp(value):
    x = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if x.tzinfo is None:
        x = x.replace(tzinfo=timezone.utc)
    return x.astimezone(timezone.utc)


def match_key(gw, home, away, kickoff, hs, a_s):
    return (integer(gw), integer(home), integer(away), stamp(kickoff),
            integer(hs), integer(a_s))


def compute(root, *, players, fixtures, season, cutoff, settled_gameweeks):
    if not re.fullmatch(r"20[0-9]{2}-[0-9]{2}", season):
        raise ValueError("Invalid season")
    year = int(season[:4])
    if int(season[-2:]) != (year + 1) % 100:
        raise ValueError("Invalid season identity")
    root = Path(root) / "data" / f"{year}-{year+1}"
    hashes = {}
    def read(relative, required):
        raw = (root / relative).read_bytes()
        hashes[relative] = sha256(raw).hexdigest()
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
        if not set(required) <= set(reader.fieldnames or []):
            raise ValueError(f"Missing provider columns: {relative}")
        return list(reader)

    id_map = {}
    for row in read("players.csv", ("player_id", "player_code", "position")):
        pid, code = integer(row["player_id"]), integer(row["player_code"])
        if pid <= 0 or code <= 0 or pid in id_map:
            raise ValueError("Invalid or duplicate provider player identity")
        id_map[pid] = (code, row["position"])
    roster = {p["player_code"]: p["position"] for p in players}
    if len(roster) != len(players):
        raise ValueError("Duplicate official stable player code")
    for p in players:
        match = id_map.get(p["player_id"])
        if match is not None and match[0] != p["player_code"]:
            raise ValueError("Provider and official player IDs disagree")

    expected = {match_key(f["gameweek"], f["home_code"], f["away_code"], f["kickoff_time"],
                          f["home_score"], f["away_score"]): f["fixture_id"] for f in fixtures}
    if len(expected) != len(fixtures) or set(settled_gameweeks) != {k[0] for k in expected}:
        raise ValueError("Invalid official settled fixture coverage")
    used, all_matches, all_shots, coverage = set(), [], [], set()
    excluded_player_rows = excluded_shots = 0
    limit = instant(cutoff)

    for gw in sorted(settled_gameweeks):
        folder = f"By Gameweek/GW{gw}"
        dates = {}
        for row in read(folder+"/matches.csv", ("match_id","tournament","finished","kickoff_time",
                  "home_team","away_team","home_score","away_score","gameweek")):
            mid = row["match_id"]
            if "-prem-" not in mid.lower():
                continue
            if row["finished"].lower() != "true":
                continue
            key = match_key(row["gameweek"], row["home_team"], row["away_team"],
                            row["kickoff_time"], row["home_score"], row["away_score"])
            if key not in expected or key in used or mid in dates or key[0] != gw or key[3] >= limit:
                raise ValueError(f"Provider fixture does not reconcile: GW{gw} {mid}")
            used.add(key)
            dates[mid] = key[3].isoformat()
        if set(dates) == set() and any(k[0] == gw for k in expected):
            raise ValueError(f"Missing provider fixtures in GW{gw}")

        # The original kernel normalizes sparse numerical cells to zero.
        # Preserve its existing semantics, but require match and shot coverage.
        match_rows, shot_rows = defaultdict(int), defaultdict(int)
        for row in read(folder+"/playermatchstats.csv", ("match_id","player_id","minutes_played","xg","xa","saves")):
            mid = row["match_id"]
            if mid not in dates:
                continue
            pid = integer(row["player_id"])
            if pid not in id_map:
                excluded_player_rows += 1
                continue
            code, position = id_map[pid]
            match_rows[mid] += 1
            all_matches.append(dict(season_label=season, match_id=mid, player_code=code,
                historical_position=position, match_date=dates[mid],
                **{k: float(row[k] or 0) for k in ("minutes_played","xg","xa","saves")}))
        for row in read(folder+"/shots.csv", ("match_id","player_id","shot_index","situation","xg")):
            mid = row["match_id"]
            if mid not in dates:
                continue
            shot_rows[mid] += 1
            pid = integer(row["player_id"]) if row["player_id"] else None
            if pid not in id_map:
                if row["situation"].lower() == "penalty":
                    raise ValueError(f"Unmapped penalty: {mid}")
                excluded_shots += 1
                continue
            all_shots.append(dict(season_label=season, match_id=mid, player_code=id_map[pid][0],
                shot_index=integer(row["shot_index"]), situation=row["situation"], xg=float(row["xg"] or 0)))
        for mid in dates:
            if not match_rows[mid] or not shot_rows[mid]:
                raise ValueError(f"Missing match or shot ledger: {mid}")
            coverage.add((season,mid))

    if used != set(expected) or not expected:
        raise ValueError("Provider does not cover every official settled fixture")
    rates = player_rates(all_matches, all_shots, shot_coverage=coverage,
                         roster=roster, cutoff=cutoff)
    return rates, dict(scope="private_original_current_season_rate_inputs",
                       fixtures=len(used), player_match_rows=len(all_matches),
                       shot_rows=len(all_shots), excluded_unmapped_player_rows=excluded_player_rows,
                       excluded_unmapped_nonpenalty_shots=excluded_shots, source_sha256=hashes)


def generate(root, bundle, output):
    root, bundle, output = map(Path, (root, bundle, output))
    revision = subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()
    if revision != PIN:
        raise ValueError("Unexpected original core source revision")
    if subprocess.check_output(["git","-C",str(root),"status","--porcelain"], text=True).strip():
        raise ValueError("Provider checkout is not clean")
    initial = json.loads((bundle/"receipt.json").read_bytes())
    receipt = v3_input_bundle.verify(bundle, season=initial["season"], gameweek=initial["gameweek"])
    players = json.loads((bundle/"players.json").read_bytes())
    fixtures = json.loads((bundle/"settled_fixtures.json").read_bytes())
    rates, evidence = compute(root, players=players, fixtures=fixtures, season=receipt["season"],
                              cutoff=receipt["cutoff"], settled_gameweeks=receipt["settled_gameweeks"])
    if output.exists():
        raise ValueError("Choose a new rate output directory")
    raw = canonical(rates)
    report = dict(evidence, source_commit=revision, snapshot_id=receipt["snapshot_id"],
                  season=receipt["season"], gameweek=receipt["gameweek"], cutoff=receipt["cutoff"],
                  player_count=len(rates), rates_sha256=sha256(raw).hexdigest(),
                  production_release_enabled=False, forecast_recomputed=False)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        path = Path(tmp)/"rates"
        path.mkdir()
        (path/"player_rates.json").write_bytes(raw)
        (path/"receipt.json").write_bytes(canonical(report))
        if (path/"player_rates.json").read_bytes() != raw:
            raise ValueError("Rate export readback differs")
        path.rename(output)
    print(f"Calculated original player rates for {len(rates)} players over {report['fixtures']} reconciled fixtures; no production release.")
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for flag in ("core-root","bundle","output"):
        cli.add_argument("--"+flag, required=True, type=Path)
    a = cli.parse_args()
    generate(a.core_root, a.bundle, a.output)
