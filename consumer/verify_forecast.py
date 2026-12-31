"""Validate a live master edition without recomputing or promoting predictions."""
import argparse
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path

try:
    from .freshness import FRESH_MAX_AGE, classify
except ImportError:
    from freshness import FRESH_MAX_AGE, classify

MAX_AGE = FRESH_MAX_AGE
TABLE_KEYS = {
    "player_fixture": ("player_id", "fixture_id"),
    "player_gameweek": ("player_id", "gameweek"),
    "player_horizon": ("player_id",),
    "team_fixture": ("fixture_id",),
}

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def stamp(value):
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(result.utcoffset() is not None, "Missing timezone")
    return result

def index(rows, keys):
    require(isinstance(rows, list) and bool(rows), "Empty required table")
    out = {}
    for row in rows:
        key = tuple(row[k] for k in keys)
        require(all(type(k) is int and k > 0 for k in key) and key not in out,
                "Duplicate or invalid identity")
        out[key] = row
    return out

def finite(value, lo, hi):
    require(type(value) in (float, int) and math.isfinite(value) and lo <= value <= hi,
            "Invalid numeric forecast")
    return value

def equal(a, b):
    require(math.isclose(a, b, abs_tol=1e-7, rel_tol=1e-9), "Forecast totals disagree")

def read_metrics(directory, *, now=None, season=None, gameweek=None, deadline=None, allow_retain=True):
    """Read verified metric tables without requiring or exposing squad decisions."""
    receipt, doc = _read_edition(directory, now=now, season=season, gameweek=gameweek,
                                 deadline=deadline, allow_retain=allow_retain)
    return receipt, {key: doc[key] for key in ("metadata", "roster", "tables")}


def _read_edition(directory, *, now, season, gameweek, deadline, allow_retain=True):
    import gzip
    now = now or datetime.now(timezone.utc)
    root = Path(directory)
    path = root / "current-predictions.json"
    if path.exists():
        raw = path.read_bytes()
    else:
        with gzip.open(path.with_suffix(".json.gz"), "rb") as stream:
            raw = stream.read(256 * 1024 * 1024 + 1)
            require(len(raw) <= 256 * 1024 * 1024, "Oversized metric edition")
    def reject(value):
        raise ValueError("Nonfinite JSON token: " + value)
    doc = json.loads(raw, parse_constant=reject)
    receipt = json.loads((root / "receipt.json").read_bytes(), parse_constant=reject)
    m, tables = doc["metadata"], doc["tables"]
    require(receipt["schema_version"] == 1 and
            receipt["scope"] == "verified_live_draft_no_consumer_activation" and
            m["scope"] == "fresh_draft_forecast_no_model_promotion", "Wrong forecast scope")
    require(hashlib.sha256(raw).hexdigest() == receipt["forecast_sha256"], "Checksum mismatch")
    for key in ("season", "start_gameweek", "through_gameweek", "calculated_at",
                "target_deadline", "provider_commit", "selected_math"):
        require(m[key] == receipt[key], "Receipt mismatch: " + key)
    require(m["official_source_sha256"] == receipt["source_sha256"], "Source identity mismatch")
    start_gw = m["start_gameweek"]
    require(type(start_gw) is int and 1 <= start_gw <= 38 and m["through_gameweek"] == 38, "Wrong horizon")
    pending = m.get("provider_history_pending")
    require(pending == receipt.get("provider_history_pending"), "Provider history provenance mismatch")
    if pending is not None:
        require(isinstance(pending, dict) and pending.get("policy") == "defer_single_latest_gameweek"
                and type(pending.get("gameweek")) is int and pending["gameweek"] == start_gw - 1
                and start_gw >= 3 and m.get("settled_history_gameweeks") == list(range(1, start_gw - 1))
                and m.get("excluded_history_gameweeks") == [start_gw - 1]
                and isinstance(pending.get("match_id"), str) and bool(pending["match_id"])
                and isinstance(pending.get("missing"), list) and bool(pending["missing"])
                and all(x in ("player_match", "shots") for x in pending["missing"]),
                "Invalid provider history deferral")
    captured, target = stamp(m["calculated_at"]), stamp(m["target_deadline"])
    freshness = classify(captured, now, target, allow_retain=allow_retain)
    require(freshness["current"] or freshness["retained"], "Stale or post-deadline forecast")
    receipt = dict(receipt, freshness=freshness)
    require(season is None or m["season"] == season, "Wrong season")
    require(gameweek is None or start_gw == gameweek, "Wrong gameweek")
    require(deadline is None or target == deadline, "Wrong deadline")
    require(set(tables) == set(TABLE_KEYS) and receipt["rows"] ==
            {k: len(v) for k,v in tables.items()}, "Table count mismatch")
    ix = {k: index(tables[k], keys) for k,keys in TABLE_KEYS.items()}
    roster = index(doc["roster"], ("player_id",))
    require(set(ix["player_horizon"]) == set(roster), "Incomplete player horizon")
    require(set(ix["player_gameweek"]) == {(pid, gw) for pid, in roster
            for gw in range(start_gw, 39)}, "Incomplete weekly coverage")
    grouped = defaultdict(list)
    for (pid, fid), row in ix["player_fixture"].items():
        team = ix["team_fixture"][(fid,)]
        require((pid,) in roster and row["gameweek"] == team["gameweek"] and
                roster[(pid,)]["team_id"] in (team["home_team_id"], team["away_team_id"]),
                "Player fixture identity mismatch")
        require((pid, row["gameweek"]) in ix["player_gameweek"], "Missing weekly row")
        if row.get("decision_ready") is False:
            require(row.get("expected_minutes") is None, "Blocked incoherent row must not publish minutes")
        else:
            finite(row["expected_minutes"], 0, 90)
            if all(k in row for k in ("appearance_probability", "start_probability", "sixty_minute_probability")):
                appear = finite(row["appearance_probability"], 0, 1)
                p_start = finite(row["start_probability"], 0, 1)
                sixty = finite(row["sixty_minute_probability"], 0, 1)
                require(0 <= sixty <= p_start + 1e-12 and p_start <= appear + 1e-12,
                        "Minutes probability ordering")
                p_short = max(0.0, appear - sixty)
                low = sixty * 60 + p_short * 1
                high = min(sixty * 90 + p_short * 59, 90 * appear)
                require(low - 1e-8 <= row["expected_minutes"] <= high + 1e-8,
                        "Expected minutes outside coherent support")
                bins = row.get("minutes_bins")
                if isinstance(bins, dict):
                    keys = ("0", "1-59", "60-89", "90")
                    require(all(k in bins for k in keys), "Minutes bins missing keys")
                    masses = [finite(bins[k], 0, 1) for k in keys]
                    equal(math.fsum(masses), 1)
                    equal(bins["0"], 1 - appear)
                    equal(bins["1-59"], appear - sixty)
                    equal(bins["60-89"] + bins["90"], sixty)
        finite(row["fixture_expected_points"], -20, 200)
        equal(row["analytical_xpts"], row["fixture_expected_points"])
        grouped[(pid, row["gameweek"])].append(row)
    for key, row in ix["player_gameweek"].items():
        parts = grouped[key]
        require(row["fixture_count"] == len(parts), "Fixture count mismatch")
        require(row["coverage"] in ("complete", "blank", "pending"), "Unknown coverage")
        if row["coverage"] != "pending":
            equal(row["expected_minutes"], math.fsum(x["expected_minutes"] for x in parts))
            equal(row["analytical_xpts"], math.fsum(x["fixture_expected_points"] for x in parts))
            equal(row["analytical_xpts"], row["gameweek_expected_points"])
    for row in ix["team_fixture"].values():
        require(start_gw <= row["gameweek"] <= 38, "Team fixture outside horizon")
        for side in ("home", "away"):
            attack = finite(row["attack_fdr_" + side], 1, 5)
            defence = finite(row["defence_fdr_" + side], 1, 5)
            equal(row["overall_fdr_" + side], (attack + defence) / 2)
            finite(row[side + "_clean_sheet_probability"], 0, 1)
            finite(row["model_lambda_" + side], 0, 40)
        equal(math.fsum(finite(row[k], 0, 1) for k in
              ("home_win_probability", "draw_probability", "away_win_probability")), 1)
    return receipt, doc


def validate(directory, *, now=None, season=None, gameweek=None, deadline=None, allow_retain=True):
    receipt, doc = _read_edition(directory, now=now, season=season, gameweek=gameweek,
                                 deadline=deadline, allow_retain=allow_retain)
    start = receipt["start_gameweek"]
    wildcard = doc["decisions"]["generic_wildcard_draft"]
    weeks = list(range(start, min(start+10, 39)))
    require(wildcard["analysis_gameweeks"] == weeks, "Wrong Wildcard horizon")
    pending = any(r["coverage"] == "pending" and r["gameweek"] in weeks
                  for r in doc["tables"]["player_gameweek"])
    if pending:
        require(wildcard["status"] == "blocked_pending_schedule",
                "Wildcard must disclose pending schedule")
    else:
        require(wildcard["status"] == "ready" and
                len(wildcard["independent_weekly_xi_checks"]) == len(weeks),
                "Incomplete generic Wildcard validation")
    require(bool(doc["decisions"]["generic_free_hit_draft"]) and bool(doc["decisions"]["plans"]),
            "Missing generic Free Hit or lineup plans")
    return receipt

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("--season")
    p.add_argument("--gameweek", type=int)
    p.add_argument("--deadline", type=stamp)
    p.add_argument("--require-fresh", action="store_true",
                   help="Reject retained editions older than the fresh window or past deadline")
    a = p.parse_args()
    r = validate(a.directory, season=a.season, gameweek=a.gameweek, deadline=a.deadline,
                 allow_retain=not a.require_fresh)
    print("Verified forecast edition:", r["forecast_sha256"], r["rows"])
