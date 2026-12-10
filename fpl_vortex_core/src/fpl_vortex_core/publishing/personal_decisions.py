"""Private, same-edition lineup and single-transfer decisions. No FPL writes."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from math import fsum, isfinite
import os
from pathlib import Path
import re

from ..contracts.fpl_scoring import transfer_hit_points

POSITIONS = {"GK": 2, "DEF": 5, "MID": 5, "FWD": 3}


def integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError("Invalid integer in forecast or manager state")
    return value


def instant(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("Missing timezone")
    return stamp


def lineup(ids, roster, points):
    """Exact best legal XI with captain counted twice. Ties break on player ID."""
    order = lambda pid: (-points[pid], pid)
    groups = {position: sorted((i for i in ids if roster[i]["position"] == position),
                               key=order) for position in POSITIONS}
    best = None
    for d in range(3, 6):
        for m in range(2, 6):
            f = 10-d-m
            if not 1 <= f <= 3:
                continue
            xi = tuple(groups["GK"][:1] + groups["DEF"][:d] + groups["MID"][:m] + groups["FWD"][:f])
            captain, vice = sorted(xi, key=order)[:2]
            total = fsum([*(points[i] for i in xi), points[captain]])
            key = (-total, tuple(sorted(xi)))
            if best is None or key < best[0]:
                bench = groups["GK"][1:] + sorted(set(ids)-set(xi)-set(groups["GK"][1:]), key=order)
                best = (key, dict(xi=list(xi), bench=bench, captain_id=captain, vice_captain_id=vice,
                                  captain_adjusted_xpts=total))
    return best[1]


def recommend(raw, receipt, state, *, expected_sha256, now=None, horizon=5):
    """Rank legal one-move options against holding using matching weekly xPts.

    Transfer advice omits future trades, chips, autosubs, price changes and
    the opportunity cost of rolling a free transfer. It never executes a move.
    """
    digest = sha256(raw).hexdigest()
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256) or digest != expected_sha256 or digest != receipt["forecast_sha256"]:
        raise ValueError("Forecast digest mismatch")
    doc = json.loads(raw)
    meta = doc["metadata"]
    for key in ("season", "start_gameweek", "target_deadline", "calculated_at"):
        if meta[key] != receipt[key]:
            raise ValueError("Forecast receipt identity mismatch")
    season, gw = meta["season"], integer(meta["start_gameweek"], 1, 38)
    deadline = instant(meta["target_deadline"])
    now = now or datetime.now(timezone.utc)
    for value in (meta["calculated_at"], state["captured_at"]):
        if not timedelta(0) <= now-instant(value) <= timedelta(hours=12) or now >= deadline:
            raise ValueError("Stale, future-dated or post-deadline input")
    if (state["schema_version"] != 1 or state["season"] != season or state["gameweek"] != gw
            or state["source"] != "manager_confirmed" or state["active_chip"] is not None):
        raise ValueError("Unsupported or mismatched manager state; chips are not modelled")
    bank = integer(state["bank_tenths"], 0, 2000)
    free = integer(state["free_transfers"], 0, 5)
    hit = transfer_hit_points(season, 1, free)
    owned = {}
    for p in state["squad"]:
        pid = integer(p["player_id"], 1, 10000)
        if pid in owned:
            raise ValueError("Duplicate squad player")
        owned[pid] = integer(p["selling_price_tenths"], 1, 1000)
    roster = {}
    prices = {}
    for p in doc["roster"]:
        pid = integer(p["player_id"], 1, 10000)
        if pid in roster or p["position"] not in POSITIONS:
            raise ValueError("Invalid forecast roster")
        if type(p["price"]) not in (int, float) or not isfinite(p["price"]):
            raise ValueError("Invalid player price")
        price = round(p["price"]*10)
        if abs(p["price"]*10-price) > 1e-7:
            raise ValueError("Player price not in tenths")
        prices[pid] = integer(price, 1, 1000)
        integer(p["team_id"], 1, 100)
        roster[pid] = p
    if not owned.keys() <= roster.keys() or Counter(roster[i]["position"] for i in owned) != POSITIONS:
        raise ValueError("Invalid 15-player manager squad")
    if any(owned[i] > prices[i] for i in owned):
        raise ValueError("Selling price cannot exceed current market price")
    weeks = list(range(gw, min(gw+integer(horizon, 1, 5), 39)))
    scores = {week:{} for week in weeks}
    seen = set()
    for r in doc["tables"]["player_gameweek"]:
        week, pid = r["gameweek"], r["player_id"]
        if week not in scores:
            continue
        if (week, pid) in seen or pid not in roster or r["season"] != season or r["team_id"] != roster[pid]["team_id"]:
            raise ValueError("Mismatched or duplicated forecast row")
        seen.add((week, pid))
        if r["coverage"] == "pending":
            continue
        xp = r["gameweek_expected_points"]
        if r["coverage"] not in ("complete", "blank") or type(xp) not in (float, int) or not isfinite(xp) or (r["coverage"] == "blank" and xp != 0):
            raise ValueError("Invalid weekly forecast")
        scores[week][pid] = xp
    complete = set.intersection(*(set(m) for m in scores.values()))
    if not owned.keys() <= complete:
        raise ValueError("Own squad has incomplete canonical forecasts")
    base_ids = set(owned)
    routes = lambda ids: [dict(gameweek=w, **lineup(ids,roster,scores[w])) for w in weeks]
    base = routes(base_ids)
    baseline = fsum(r["captain_adjusted_xpts"] for r in base)
    options = []
    for out in sorted(owned):
        for incoming in sorted(complete-base_ids):
            newbank = bank+owned[out]-prices[incoming]
            if newbank < 0 or roster[out]["position"] != roster[incoming]["position"] or roster[incoming]["status"] != "a":
                continue
            ids = (base_ids-{out})|{incoming}
            if max(Counter(roster[i]["team_id"] for i in ids).values()) > 3:
                continue
            plan = routes(ids)
            net = fsum([*(r["captain_adjusted_xpts"] for r in plan), -baseline, -hit])
            if net > 1e-8:
                options.append(dict(out_player_id=out,in_player_id=incoming,bank_after_tenths=newbank,
                                    hit_points=hit,net_expected_gain=net,next_lineup=plan[0]))
    options.sort(key=lambda r:(-r["net_expected_gain"],-r["bank_after_tenths"],r["out_player_id"],r["in_player_id"]))
    return dict(schema_version=1, scope="private_manager_no_chips_single_transfer", forecast_sha256=digest,
                engine_commit=receipt["engine_commit"], run_id=receipt["run_id"], season=season, gameweek=gw,
                target_deadline=meta["target_deadline"], analysis_gameweeks=weeks,
                hold_lineups=base, transfer_options=options[:5], decision="consider_transfer" if options else "hold")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for flag in ("edition", "receipt", "state", "output"):
        cli.add_argument("--"+flag, required=True, type=Path)
    cli.add_argument("--forecast-sha256", required=True)
    args = cli.parse_args()
    if args.output.resolve() in {args.edition.resolve(), args.receipt.resolve(), args.state.resolve()}:
        raise ValueError("Refusing to overwrite an input")
    result = recommend(args.edition.read_bytes(), json.loads(args.receipt.read_bytes()),
                       json.loads(args.state.read_bytes()), expected_sha256=args.forecast_sha256)
    payload = json.dumps(result, allow_nan=False).encode()+b"\n"
    with os.fdopen(os.open(args.output, os.O_CREAT|os.O_EXCL|os.O_WRONLY, 0o600), "wb") as f:
        f.write(payload)


if __name__ == "__main__":
    main()
