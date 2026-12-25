"""Fixture congestion and external-schedule rotation for FPL Data minutes.

Premier League rest days come from official kickoff times. European, cup and
international matches are used only when a verified schedule table supplies
them. An empty or missing table is an offline fallback: no fixtures, results
or travel are invented.
"""
from datetime import datetime, timezone
from math import isfinite
from pathlib import Path
import json

SHORT_REST_DAYS = 3.0
NORMAL_REST_DAYS = 6.0
COMPETITIONS = {
    "UCL": "ucl_midweek",
    "UEL": "europa_midweek",
    "UECL": "conference_midweek",
    "FA_CUP": "fa_cup",
    "EFL_CUP": "efl_cup",
    "INTERNATIONAL": "international",
}
ROLE_ROTATION = {"GK": 0.12, "GKP": 0.12, "DEF": 0.35, "MID": 0.62, "FWD": 0.70}


def _stamp(value):
    if not value:
        return None
    text = str(value).replace("Z", "+00:00")
    result = datetime.fromisoformat(text)
    if result.tzinfo is None:
        result = result.replace(tzinfo=timezone.utc)
    return result


def _finite(value):
    return type(value) in (int, float) and isfinite(value)


def default_schedule_path(root):
    return Path(root) / "configs" / "external_schedule.json"


def load_external_schedule(path=None, *, root=None):
    """Load the configurable schedule table. Missing/empty is a safe fallback."""
    if path is None:
        if root is None:
            root = Path(__file__).resolve().parents[4]
        path = default_schedule_path(root)
    path = Path(path)
    empty = dict(schema=1, status="empty_offline_fallback", matches=[],
                 international_breaks=[], manager_rotation={},
                 source=str(path) if path else None, loaded=False)
    if not path.is_file():
        return empty
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return dict(empty, status="unreadable_offline_fallback")
    matches = doc.get("matches") if isinstance(doc.get("matches"), list) else []
    breaks = doc.get("international_breaks") if isinstance(doc.get("international_breaks"), list) else []
    rotation = doc.get("manager_rotation") if isinstance(doc.get("manager_rotation"), dict) else {}
    verified = []
    for row in matches:
        if not isinstance(row, dict):
            continue
        team_id = row.get("team_id")
        kickoff = _stamp(row.get("kickoff_time"))
        competition = str(row.get("competition") or "").upper()
        if type(team_id) is not int or team_id <= 0 or kickoff is None:
            continue
        if competition not in COMPETITIONS:
            continue
        verified.append(dict(team_id=team_id, kickoff_time=kickoff.isoformat(),
                             competition=competition, venue=row.get("venue") or "unknown",
                             opponent=row.get("opponent"),
                             travel=bool(row.get("travel") or row.get("venue") == "away")))
    clean_breaks = []
    for row in breaks:
        if not isinstance(row, dict):
            continue
        start, end = _stamp(row.get("start")), _stamp(row.get("end"))
        if start is None or end is None or end < start:
            continue
        clean_breaks.append(dict(start=start.isoformat(), end=end.isoformat(),
                                 name=row.get("name") or "international_break"))
    status = "verified_schedule" if verified or clean_breaks else "empty_offline_fallback"
    return dict(schema=1, status=status, matches=verified, international_breaks=clean_breaks,
                manager_rotation={str(k): float(v) for k, v in rotation.items()
                                  if _finite(v)},
                source=str(path), loaded=True)


def _pl_kickoffs(team_fixtures):
    by_team = {}
    for row in team_fixtures or []:
        kickoff = _stamp(row.get("kickoff_time"))
        if kickoff is None:
            continue
        for side, team_key in (("home", "home_team_id"), ("away", "away_team_id")):
            team_id = row.get(team_key)
            if type(team_id) is not int:
                continue
            by_team.setdefault(team_id, []).append(
                dict(kickoff=kickoff, fixture_id=row.get("fixture_id"),
                     venue=side, competition="PL", travel=side == "away"))
    for team_id in by_team:
        by_team[team_id].sort(key=lambda r: r["kickoff"])
    return by_team


def _in_break(kickoff, breaks):
    for row in breaks:
        start, end = _stamp(row["start"]), _stamp(row["end"])
        if start <= kickoff <= end:
            return row
    return None


def _after_break(kickoff, breaks, window_days=6.0):
    latest = None
    for row in breaks:
        end = _stamp(row["end"])
        delta = (kickoff - end).total_seconds() / 86400.0
        if 0 <= delta <= window_days:
            latest = row
    return latest


def team_congestion(team_id, kickoff, *, pl_calendar, schedule, venue="home"):
    """Congestion context for one club fixture. Never invents missing matches."""
    kickoff = _stamp(kickoff)
    flags = []
    rest_days = None
    previous = None
    history = list(pl_calendar.get(team_id, []))
    for match in schedule.get("matches") or []:
        if match["team_id"] != team_id:
            continue
        history.append(dict(kickoff=_stamp(match["kickoff_time"]), fixture_id=None,
                            venue=match.get("venue") or "unknown",
                            competition=match["competition"],
                            travel=bool(match.get("travel"))))
    history = [row for row in history if row["kickoff"] is not None]
    history.sort(key=lambda r: r["kickoff"])
    if kickoff is not None:
        prior = [row for row in history if row["kickoff"] < kickoff]
        if prior:
            previous = prior[-1]
            rest_days = (kickoff - previous["kickoff"]).total_seconds() / 86400.0
        nearby = [row for row in history
                  if row["competition"] != "PL" and abs((row["kickoff"] - kickoff).total_seconds()) <= 4.5 * 86400]
        for row in nearby:
            flag = COMPETITIONS.get(row["competition"])
            if flag and flag not in flags:
                flags.append(flag)
            if row.get("travel") or row.get("venue") == "away":
                if "away_travel" not in flags:
                    flags.append("away_travel")
        br = _in_break(kickoff, schedule.get("international_breaks") or [])
        post = _after_break(kickoff, schedule.get("international_breaks") or [])
        if br:
            flags.append("international_window")
        if post:
            flags.append("post_international_break")
    if rest_days is not None and rest_days <= SHORT_REST_DAYS:
        flags.append("short_rest")
    elif rest_days is not None and rest_days < NORMAL_REST_DAYS:
        flags.append("tight_rest")
    if schedule.get("status") == "empty_offline_fallback":
        flags.append("external_schedule_empty")
    elif not schedule.get("loaded"):
        flags.append("external_schedule_unavailable")
    manager = schedule.get("manager_rotation") or {}
    propensity = manager.get(str(team_id), manager.get(team_id, 1.0))
    if not _finite(propensity):
        propensity = 1.0
    propensity = min(1.5, max(0.5, float(propensity)))
    severity = 0.0
    if rest_days is not None:
        if rest_days <= SHORT_REST_DAYS:
            severity += 0.34
        elif rest_days < NORMAL_REST_DAYS:
            severity += 0.14
    if "ucl_midweek" in flags:
        severity += 0.22
    if "europa_midweek" in flags or "conference_midweek" in flags:
        severity += 0.16
    if "fa_cup" in flags or "efl_cup" in flags:
        severity += 0.12
    if "away_travel" in flags:
        severity += 0.08
    if "post_international_break" in flags or "international_window" in flags:
        severity += 0.18
    severity = min(0.85, severity * propensity)
    factor = max(0.55, 1.0 - severity)
    return dict(rest_days=None if rest_days is None else round(rest_days, 4),
                congestion_factor=round(factor, 6),
                severity=round(severity, 6),
                congestion_flags=flags,
                previous_competition=None if previous is None else previous["competition"],
                manager_rotation_propensity=propensity,
                schedule_status=schedule.get("status"),
                venue=venue)


def role_rotation_weight(position, row=None):
    weight = ROLE_ROTATION.get(position or "MID", 0.55)
    if row and str(row.get("status") or "").lower() in ("d",):
        weight = min(1.0, weight + 0.15)
    return weight


def fixture_congestion_index(team_fixtures, schedule):
    calendar = _pl_kickoffs(team_fixtures)
    index = {}
    for row in team_fixtures or []:
        kickoff = row.get("kickoff_time")
        fid = row.get("fixture_id")
        for side, team_key in (("home", "home_team_id"), ("away", "away_team_id")):
            team_id = row.get(team_key)
            if type(team_id) is not int or fid is None:
                continue
            index[(team_id, fid)] = team_congestion(
                team_id, kickoff, pl_calendar=calendar, schedule=schedule, venue=side)
    return index
