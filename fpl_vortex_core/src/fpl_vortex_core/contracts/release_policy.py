"""Fail-closed admission checks for new Master Engine consumers.

This is a pure policy helper, not a production publisher. The production release
switch remains disabled until model promotion and integration are verified.
"""
from datetime import timedelta
from math import isfinite
import re
from ..ingestion.point_in_time import instant

_SHA = re.compile(r"^[0-9a-f]{64}$")

def _require(condition, reason):
    if not condition:
        raise ValueError(reason)

def admit_forecast(snapshot, *, now, expected_season, expected_gameweek, policy):
    _require(policy["mode"] == "production" and
             policy["production_release_enabled"] is True, "Production release disabled")
    rule = policy["forecast"]
    for key in ("allow_legacy_fallback", "allow_seed_fallback", "allow_mixed_snapshot_ids"):
        _require(rule[key] is False, "Unsafe fallback policy")
    _require(snapshot["season"] == expected_season, "Wrong season")
    _require(snapshot["gameweek"] == expected_gameweek, "Wrong gameweek")
    _require(bool(_SHA.fullmatch(snapshot["snapshot_id"])), "Invalid snapshot identity")
    now = instant(now)
    cutoff = instant(snapshot["data_cutoff_timestamp"])
    generated = instant(snapshot["generated_at"])
    deadline = instant(snapshot["target_deadline"])
    expiry = instant(snapshot["valid_until"])
    age = rule["max_age_hours"]
    _require(isinstance(age, (float, int)) and not isinstance(age, bool)
             and isfinite(age) and 0 < age <= 24, "Invalid freshness policy")
    _require(cutoff <= generated <= now < expiry, "Invalid or expired forecast")
    _require(now - cutoff <= timedelta(hours=age), "Stale input data")
    _require(generated < deadline and now < deadline and
             snapshot["forecast_mode"] == "pre_deadline", "Not current pre-deadline forecast")
    q = snapshot["quality"]
    for key in ("release_status", "team_forecast_status", "player_forecast_status", "decision_status"):
        _require(q[key] == "validated", "Unvalidated forecast: " + key)
    _require(not q["missing_sources"], "Required sources missing")
    verify_current_sources(snapshot, now=now, rule=rule)
    return snapshot["snapshot_id"]

def admit_render(receipt, *, snapshot_id, gameweek, model_version, design_digest,
                 template_digest, run_id, run_started_at):
    """Validate provenance metadata; caller must also verify artifact bytes and media QA."""
    for key, expected in (("snapshot_id", snapshot_id), ("gameweek", gameweek),
                          ("model_version", model_version), ("design_sha256", design_digest),
                          ("template_sha256", template_digest), ("run_id", run_id)):
        _require(receipt[key] == expected, "Render mismatch: " + key)
    for key in ("snapshot_id", "design_sha256", "template_sha256", "artifact_sha256"):
        _require(bool(_SHA.fullmatch(receipt[key])), "Invalid digest: " + key)
    _require(receipt["origin"] == "fresh_render", "Legacy or cached render forbidden")
    _require(instant(receipt["rendered_at"]) >= instant(run_started_at), "Old render timestamp")
    _require(receipt["qa_passed"] is True, "Media quality gate failed")
    return receipt["artifact_sha256"]


def verify_render_artifact(path, receipt, *, now, **expected):
    """Check actual fresh media bytes after validating the bound render receipt.

    Use on a private, immutable run workspace. This verifies provenance and bytes,
    not the truth of a QA assertion; actual media QA must run separately.
    """
    import hashlib
    import os
    import stat
    from pathlib import Path

    digest = admit_render(receipt, **expected)
    _require(instant(receipt["rendered_at"]) <= instant(now), "Future render timestamp")
    path = Path(path)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    _require(not path.is_symlink() and path.is_file(), "Expected a regular file")
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        raise ValueError("Expected a regular file") from exc
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        _require(stat.S_ISREG(before.st_mode), "Expected a regular file")
        _require(before.st_size > 0, "Empty render artifact")
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
        after = os.fstat(stream.fileno())
        _require((before.st_size, before.st_mtime_ns, before.st_ctime_ns) ==
                 (after.st_size, after.st_mtime_ns, after.st_ctime_ns), "Render changed during verification")
    _require(actual == digest, "Render artifact checksum mismatch")
    return digest


def verify_current_sources(snapshot, *, now, rule):
    """Require individually fresh, point-in-time current sources, never just a fresh wrapper.

    Historical training sources are not subject to current-source freshness limits.
    The trusted policy must explicitly name the current source roster and limits.
    """
    required = rule.get("current_source_max_age_hours")
    _require(isinstance(required, dict) and bool(required), "Current source roster not configured")
    sources = {}
    for source in snapshot.get("sources", []):
        sid = source["source_id"]
        _require(isinstance(sid, str) and bool(sid.strip()) and sid not in sources, "Duplicate or invalid source identity")
        sources[sid] = source
    cutoff = instant(snapshot["data_cutoff_timestamp"])
    for sid, age in required.items():
        _require(type(age) in (int, float) and isfinite(age) and 0 < age <= rule["max_age_hours"], "Invalid source freshness limit")
        _require(sid in sources, "Missing current source: " + sid)
        source = sources[sid]
        _require(source["evidence_class"] == "point_in_time", "Unverified current source: " + sid)
        _require(isinstance(source["sha256"], str) and bool(_SHA.fullmatch(source["sha256"])), "Invalid source digest: " + sid)
        observed = instant(source["observed_at"])
        effective = instant(source["effective_at"])
        _require(effective <= observed <= cutoff <= now, "Invalid current source chronology: " + sid)
        _require(now - effective <= timedelta(hours=age), "Stale current source: " + sid)
    return tuple(sorted(required))


def admit_live_review(snapshot, *, now, expected_season, expected_gameweek,
                      expected_fixture_ids, policy):
    """Admit current review observations, never a forecast or an old completed round.

    The fixture IDs must come from the independently verified current schedule.
    Consumers may report only completed fixture observations as completed results.
    """
    _require(policy["mode"] == "production" and
             policy["production_release_enabled"] is True, "Production release disabled")
    rule = policy["live_review"]
    for key in ("allow_legacy_fallback", "allow_seed_fallback", "allow_mixed_snapshot_ids"):
        _require(rule[key] is False, "Unsafe fallback policy")
    _require(snapshot["season"] == expected_season, "Wrong season")
    _require(snapshot["gameweek"] == expected_gameweek, "Wrong gameweek")
    _require(snapshot["forecast_mode"] == "live_update", "Not a live review")
    _require(isinstance(snapshot["snapshot_id"], str) and bool(_SHA.fullmatch(snapshot["snapshot_id"])), "Invalid snapshot identity")
    now = instant(now)
    cutoff = instant(snapshot["data_cutoff_timestamp"])
    generated = instant(snapshot["generated_at"])
    deadline = instant(snapshot["target_deadline"])
    expiry = instant(snapshot["valid_until"])
    age = rule["max_age_hours"]
    _require(type(age) in (int, float) and isfinite(age) and 0 < age <= 24, "Invalid freshness policy")
    _require(deadline <= cutoff <= generated <= now < expiry, "Invalid or expired review")
    _require(now - cutoff <= timedelta(hours=age), "Stale review data")
    quality = snapshot["quality"]
    _require(quality["release_status"] == "validated" and not quality["missing_sources"], "Unvalidated review or missing sources")
    verify_current_sources(snapshot, now=now, rule=rule)
    expected = tuple(expected_fixture_ids)
    _require(bool(expected) and all(type(fid) is int and fid > 0 for fid in expected)
             and len(set(expected)) == len(expected), "Invalid expected fixture identities")
    fixtures = {}
    for row in snapshot["fixtures"]:
        fid = row["fixture_id"]
        _require(type(fid) is int and fid > 0 and fid not in fixtures, "Invalid or duplicate fixture identity")
        fixtures[fid] = row
    target = {fid: row for fid, row in fixtures.items() if row["gameweek"] == expected_gameweek}
    _require(set(target) == set(expected), "Review fixture coverage mismatch")
    actual = {}
    for row in snapshot["actual_fixtures"]:
        fid = row["fixture_id"]
        _require(fid in fixtures and fid not in actual, "Unknown or duplicate actual fixture")
        if fid in target:
            _require(deadline <= instant(row["observed_at"]) <= cutoff, "Invalid actual observation time")
            _require(row["status"] == target[fid]["status"] and row["status"] in ("provisional", "settled"), "Actual fixture status mismatch")
            _require(all(type(row[k]) is int and row[k] >= 0 for k in ("home_goals", "away_goals")), "Invalid actual score")
        actual[fid] = row
    groups = {k: [] for k in ("scheduled", "postponed", "started", "provisional", "settled")}
    for fid, row in sorted(target.items()):
        status = row["status"]
        _require(status in groups, "Unknown fixture status")
        _require((fid in actual) == (status in ("provisional", "settled")), "Incomplete or premature actual results")
        groups[status].append(fid)
    finished = groups["provisional"] + groups["settled"]
    unfinished = groups["scheduled"] + groups["postponed"] + groups["started"]
    seen_players = set()
    for row in snapshot["actual_player_fixtures"]:
        fid = row["fixture_id"]
        _require(fid in fixtures, "Unknown player fixture")
        if fid not in target:
            continue
        identity = (fid, row["player_id"])
        _require(identity not in seen_players and fid in finished, "Duplicate or unfinished player observation")
        _require(row["status"] == target[fid]["status"] and deadline <= instant(row["observed_at"]) <= cutoff, "Invalid player observation")
        seen_players.add(identity)
    expected_status = ("unavailable" if not finished else "mixed" if unfinished or (groups["provisional"] and groups["settled"])
                       else "provisional" if groups["provisional"] else "settled")
    _require(quality["observations_status"] == expected_status, "Review observation quality mismatch")
    return {"snapshot_id": snapshot["snapshot_id"], "gameweek": expected_gameweek,
            "fixture_groups": groups, "complete": not unfinished and not groups["provisional"],
            "must_disclose_incomplete": bool(unfinished or groups["provisional"]),
            "completed_fixture_ids": sorted(finished), "remaining_fixture_ids": sorted(unfinished)}
