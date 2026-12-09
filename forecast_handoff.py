"""Validate a canonical Phase 12 handoff; never promote research or publish."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import tempfile

MODEL = "VORTEX-V3-LIVE-ROLE-VERIFIED-DEFCON"
DECISION_MODEL = "VORTEX-V3.3-FPL-DECISION-ENGINE-ROLL-TRANSFER"
CORE_FILES = (
    "player_fixture_forecast.json", "player_gameweek_forecast.json",
    "player_horizon_forecast.json", "team_projected_goals.json",
    "team_probabilities.json", "team_fdr.json",
)
DECISION_FILES = ("decision_forecast.json", "current_squad_decisions_publishable.json")
MAX_FILE = 24 * 1024 * 1024


def instant(value):
    time = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if time.utcoffset() is None:
        raise ValueError("Phase 12 timestamps must have timezones")
    return time


def parse(raw):
    def invalid(value):
        raise ValueError("Non-finite Phase 12 JSON value: " + value)
    return json.loads(raw, parse_constant=invalid)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(doc):
    return json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def read_file(directory, name):
    path = directory / name
    if path.is_symlink():
        raise ValueError("Symlink refused: " + name)
    with path.open("rb") as stream:
        raw = stream.read(MAX_FILE + 1)
    if len(raw) > MAX_FILE:
        raise ValueError("Oversized Phase 12 file: " + name)
    return raw


def unique(rows, keys):
    result = {}
    if not isinstance(rows, list) or not rows:
        raise ValueError("Missing forecast rows")
    for row in rows:
        identity = tuple(row[k] for k in keys)
        if any(type(i) is not int or i < 1 for i in identity) or identity in result:
            raise ValueError("Duplicate or invalid forecast key: " + ", ".join(keys))
        result[identity] = row
    return result


def numbers(row, fields):
    for name, lo, hi in fields:
        v = row[name]
        if type(v) not in (int, float) or not math.isfinite(v) or not lo <= v <= hi:
            raise ValueError(f"Invalid forecast value: {name}")


def audit(directory, *, season, gameweek, deadline, now=None, require_decisions=True):
    directory = Path(directory)
    now = now or datetime.now(timezone.utc)
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}", season) or type(gameweek) is not int or not 1 <= gameweek <= 38:
        raise ValueError("Expected a valid official season and gameweek")
    manifest_raw = read_file(directory, "manifest.json")
    m = parse(manifest_raw)
    identity = m["snapshot_id"]
    if not isinstance(identity, str) or not re.fullmatch(r"[0-9A-Za-z_-]{1,120}", identity):
        raise ValueError("Invalid Phase 12 snapshot ID")
    if (m["schema_version"] != 12 or m["season"] != season or type(m["gameweek"]) is not int
            or m["gameweek"] != gameweek or instant(m["deadline_time"]) != deadline
            or m["immutable_forecast_package"] is not True or m["is_pre_deadline"] is not True):
        raise ValueError("Phase 12 snapshot does not match the official target")
    if digest(canonical({k: v for k, v in m.items() if k != "package_sha256"})) != m["package_sha256"]:
        raise ValueError("Phase 12 manifest checksum mismatch")
    if m["phase_versions"]["phase10"] != MODEL or m["phase_versions"]["phase11"] != DECISION_MODEL:
        raise ValueError("Unsupported model or decision version")
    generated = instant(m["forecast_timestamp"])
    if not generated <= now < deadline or now - generated > timedelta(hours=24):
        raise ValueError("Phase 12 forecast is stale, future-dated, or deadline has passed")
    files = {"manifest.json": manifest_raw}
    reasons = []
    added = CORE_FILES + (DECISION_FILES if require_decisions else ())
    if not set(added) <= set(m["contents"]):
        raise ValueError("Phase 12 manifest omits required forecast files")
    for filename in added:
        files[filename] = read_file(directory, filename)
    fixtures, weekly, horizons, goals, probs, fdr = [parse(files[n]) for n in CORE_FILES]
    fx = unique(fixtures, ("player_id", "fixture_id"))
    gw = unique(weekly, ("player_id", "gameweek"))
    hs = unique(horizons, ("player_id",))
    tables = [unique(table, ("fixture_id",)) for table in (goals, probs, fdr)]
    if any(tab.keys() != tables[0].keys() for tab in tables[1:]):
        raise ValueError("Team forecast fixture coverage disagrees")
    if {pid for pid, _ in gw} != {pid for pid, in hs}:
        raise ValueError("Player horizon and gameweek coverage disagrees")
    group = defaultdict(list)
    for (pid, fid), row in fx.items():
        numbers(row, (("expected_minutes", 0, 90), ("fixture_expected_points", -20, 200)))
        match = tables[0][(fid,)]
        fixture_signature = tuple(match[k] for k in ("gameweek", "home_team_id", "away_team_id"))
        if any(tuple(tab[(fid,)][k] for k in ("gameweek", "home_team_id", "away_team_id")) != fixture_signature for tab in tables[1:]):
            raise ValueError("Team forecast identities disagree")
        if (row["model_version"] != MODEL or row["gameweek"] != match["gameweek"]
                or row["team_id"] not in fixture_signature[1:] or (pid,) not in hs):
            raise ValueError("Player fixture does not match team, gameweek or model")
        group[pid, row["gameweek"]].append(row)
    for key, row in gw.items():
        parts = group[key]
        n = row["fixture_count"]
        if key[1] != gameweek or type(n) is not int or n != len(parts):
            raise ValueError("Target gameweek fixture count differs")
        numbers(row, (("expected_minutes", 0, 90*n), ("gameweek_expected_points", -20*n, 200*n)))
        for total, part in [("expected_minutes", "expected_minutes"), ("gameweek_expected_points", "fixture_expected_points")]:
            if not math.isclose(row[total], math.fsum(x[part] for x in parts), abs_tol=1e-6):
                raise ValueError("Gameweek total disagrees with fixtures: " + total)
    flags = m["production_flags"]
    for flag in ("phase7_validation_evidence_ready", "phase10_decision_release_ready", "phase11_actionable"):
        if flags.get(flag) is not True:
            reasons.append(flag + "_not_open")
    if flags.get("phase11_output_mode") != "ACTIONABLE_VALIDATED_MODEL":
        reasons.append("phase11_research_only")
    if not require_decisions:
        reasons.append("decision_files_not_checked")
    else:
        research, published = [parse(files[n]) for n in DECISION_FILES]
        for record in (research, published):
            if (record.get("gameweek"), record.get("phase11_version"), record.get("schema_version")) != (gameweek, DECISION_MODEL, 11):
                raise ValueError("Decision output identity conflicts with Phase 12")
        if not reasons:
            if (research != published or any(published.get(k) is not True for k in
                    ("actionable", "upstream_phase10_released", "before_deadline", "squad_state_fresh"))
                    or published.get("output_mode") != "ACTIONABLE_VALIDATED_MODEL"):
                raise ValueError("Decision approval or input evidence conflicts with manifest")
            lineup, bench = published["recommended_lineup"], published["bench_order"]
            players = unique(lineup + bench, ("player_id",))
            if len(lineup) != 11 or len(bench) != 4 or not all((k[0], gameweek) in gw for k in players):
                raise ValueError("Expected 15 distinct known squad players (11 + 4)")
            positions = Counter(row["position"] for row in lineup + bench)
            if positions != {"GK": 2, "DEF": 5, "MID": 5, "FWD": 3}:
                raise ValueError("Squad position constraints failed")
            xi = Counter(row["position"] for row in lineup)
            if xi["GK"] != 1 or xi["DEF"] < 3 or xi["MID"] < 2 or xi["FWD"] < 1:
                raise ValueError("Starting XI formation is illegal")
            if max(Counter(gw[pid, gameweek]["team_id"] for pid, in players).values()) > 3:
                raise ValueError("Squad exceeds FPL club limit")
    receipt = {"status": "blocked" if reasons else "canonical_output_checks_passed",
               "production_release_enabled": False, "reasons": reasons, "season": season,
               "gameweek": gameweek, "deadline": deadline.isoformat(), "forecast_timestamp": generated.isoformat(),
               "snapshot_id": identity, "player_gameweek_rows": len(gw), "player_fixture_rows": len(fx),
               "team_fixture_rows": len(tables[0]), "files": {name: digest(data) for name, data in files.items()}}
    # This check deliberately does not certify current roster/fixture agreement
    # against a later API capture, backtest superiority, or authorize release.
    return receipt, files


def export_handoff(directory, out, **checks):
    receipt, files = audit(directory, **checks)
    out = Path(out)
    if out.exists() or out.is_symlink():
        raise ValueError("Choose a new private handoff directory")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".phase12-", dir=out.parent) as tmp:
        stage = Path(tmp) / "edition"
        stage.mkdir(mode=0o700)
        # Group output files and receipt atomically; never replace a prior edition.
        if not receipt["reasons"]:
            for name, data in files.items():
                (stage / name).write_bytes(data)
        (stage / "handoff-receipt.json").write_bytes(canonical(receipt) + b"\n")
        if out.exists():
            raise ValueError("Private handoff directory already exists")
        stage.rename(out)
    return receipt
