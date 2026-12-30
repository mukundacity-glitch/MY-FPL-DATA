"""Archived WC/FH optimizer against verified one-round Vortex inputs, offline.

Uses the archived benchmark optimizer, not the production notebook or the
standalone ep_next scoring model. No personal squad, chip, or transfer advice.
"""

import gzip
import hashlib
import json
from collections import Counter
from datetime import timedelta
from importlib import import_module
from math import isfinite
from pathlib import Path

from ..ingestion.point_in_time import instant


def run_fixture_squad(root, archive, *, expected_sha256):
    raw = Path(archive).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("Independent archive checksum mismatch")
    data = json.loads(gzip.decompress(raw))
    model = data["model"]
    core = data["bootstrap"]
    gw = data["next_gameweek"]
    events = [event for event in core["events"] if event["id"] == gw]
    if (type(gw) is not int or not 1 <= gw <= 38 or len(events) != 1
            or events[0]["is_next"] is not True or type(model["targetGw"]) is not int
            or model["targetGw"] != gw or model["season"].replace("/", "-")
            != data["period"]["season"].replace("–", "-")):
        raise ValueError("Model and roster disagree on upcoming round")
    deadline = instant(events[0]["deadline_time"])
    retrieved, computed = map(instant, (model["retrievedAt"], model["computedAt"]))
    fetched, observed = map(instant, (data["source_snapshot_at"], data["generated_at"]))
    if (not retrieved <= computed <= observed < deadline or not fetched <= observed
            or instant(model["deadlineAt"]) != deadline or observed - min(retrieved, fetched) > timedelta(hours=12)):
        raise ValueError("Unusable model or roster timestamps")
    package = "legacy_benchmarks.v1.youtube.wc_fh"
    optimizer = import_module(package + ".model")
    if Path(optimizer.__file__).resolve() != (Path(root) / "legacy_benchmarks/v1/youtube/wc_fh/model.py").resolve():
        raise ValueError("WC/FH optimizer was loaded from an unexpected archive")
    clubs = {team["id"] for team in core["teams"]}
    players, points = {}, {}
    for player in core["elements"]:
        pid = player["id"]
        if type(pid) is not int or pid <= 0 or pid in players:
            raise ValueError("Invalid/duplicate roster identity")
        players[pid] = player
    for prediction in model["predictions"]:
        pid = prediction["playerId"]
        if type(pid) is not int or pid not in players or pid in points:
            raise ValueError("Invalid/duplicate forecast player")
        rows = prediction["gameweeks"]
        if not isinstance(rows, list) or len(rows) != 1 or rows[0]["gw"] != gw:
            raise ValueError("Forecast does not have exactly one matching round")
        value = rows[0]["points"]
        if value is not None and (type(value) not in (int, float) or not isfinite(value)):
            raise ValueError("Nonfinite forecast")
        points[pid] = value
    pool = []
    for pid, player in sorted(players.items()):
        club, price = player["team"], player["now_cost"]
        pos = optimizer.POSITION.get(player["element_type"])
        if type(club) is not int or club not in clubs or type(price) is not int or price <= 0 or not pos:
            raise ValueError("Unknown roster club, price or position")
        eligible = player["status"] == "a" and player["chance_of_playing_next_round"] in (None, 100)
        pool.append(dict(id=pid, club_id=club, price_tenths=price, position=pos, eligible=eligible,
                         weekly_points={gw: points.get(pid)}))
    by_id = {row["id"]: row for row in pool}
    ids = optimizer.optimise(pool, [gw])
    squad = [by_id[pid] for pid in ids]
    positions = Counter(row["position"] for row in squad)
    spend = sum(row["price_tenths"] for row in squad)
    if (len(set(ids)) != 15 or spend > optimizer.BUDGET or positions != dict(optimizer.POSITIONS)
            or max(Counter(row["club_id"] for row in squad).values()) > 3
            or any(not row["eligible"] or row["weekly_points"][gw] is None for row in squad)):
        raise RuntimeError("Archived optimizer returned an invalid squad")
    return {"purpose": "shadow_one_round_squad_not_a_decision_backtest", "gameweek": gw,
            "archive_sha256": expected_sha256, "budget_tenths": optimizer.BUDGET,
            "cost_tenths": spend, "selected": squad,
            "lineup": optimizer.choose_lineup(squad, gw)}
