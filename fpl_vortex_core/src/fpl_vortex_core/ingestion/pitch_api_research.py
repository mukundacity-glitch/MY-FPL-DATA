"""Offline PitchAPI single-shot import; no account, network or production activation.

Input: archived response from https://pitchapi.dev/docs/shots (single-shot GET).
Pitch coordinates are direction-normalized metres; vendor IDs are not FPL IDs.
These observations describe shots already taken, never a same-match forecast.
"""
import hashlib
import json
import re


def _number(value, upper):
    if type(value) not in (int, float) or not 0 <= value <= upper:
        raise ValueError("out-of-range or missing shot measure")
    return value


def parse_shot(blob: bytes, source_url: str) -> dict:
    match = re.fullmatch(r"https://api\.pitchapi\.dev/v1/matches/(m_[A-Za-z0-9]+)/shots/(s_[A-Za-z0-9]+)", source_url)
    if not match or not isinstance(blob, bytes) or len(blob) > 262144:
        raise ValueError("expected one archived single-shot API response")
    envelope = json.loads(blob)
    if not isinstance(envelope, dict) or "error" in envelope:
        raise ValueError("invalid API envelope")
    shot = envelope.get("data")
    if not isinstance(shot, dict) or shot.get("id") != match[2]:
        raise ValueError("shot identity mismatch")
    return _row(shot, match[1], source_url, hashlib.sha256(blob).hexdigest())


def _row(shot, match_id, source_url, digest):
    player = shot.get("player")
    if not isinstance(player, dict) or not isinstance(player.get("id"), str) or not player["id"]:
        raise ValueError("missing provider player ID")
    if not isinstance(shot.get("team_id"), str) or not shot["team_id"]:
        raise ValueError("missing provider team ID")
    xgot = shot.get("expected_goals_on_target")
    return {"provider": "pitchapi", "research_only": True, "source_url": source_url,
            "source_sha256": digest, "match_id": match_id,
            "shot_id": shot["id"], "player_id": player["id"], "team_id": shot["team_id"],
            "x_m": _number(shot.get("x"), 105), "y_m": _number(shot.get("y"), 68),
            "xg": _number(shot.get("expected_goals"), 1),
            "xgot": None if xgot is None else _number(xgot, 1)}


def parse_match_shots(blob: bytes, source_url: str) -> list[dict]:
    """Read OpenAPI Shots.periods; empty list means no observations, not zero xG."""
    match = re.fullmatch(r"https://api\.pitchapi\.dev/v1/matches/(m_[A-Za-z0-9]+)/shots", source_url)
    if not match or not isinstance(blob, bytes) or len(blob) > 4_194_304:
        raise ValueError("expected an archived match-shots response")
    envelope = json.loads(blob)
    if not isinstance(envelope, dict) or "error" in envelope:
        raise ValueError("invalid API envelope")
    data = envelope.get("data")
    if not isinstance(data, dict) or data.get("match_id") != match[1] or not isinstance(data.get("periods"), list):
        raise ValueError("invalid match identity or periods")
    digest = hashlib.sha256(blob).hexdigest()
    seen = set()
    result = []
    for group in data["periods"]:
        if not isinstance(group, dict) or not isinstance(group.get("period"), str) or not group["period"] or not isinstance(group.get("shots"), list):
            raise ValueError("invalid shot period")
        for shot in group["shots"]:
            sid = shot.get("id") if isinstance(shot, dict) else None
            if not isinstance(sid, str) or not re.fullmatch(r"s_[A-Za-z0-9]+", sid) or sid in seen:
                raise ValueError("invalid or duplicate shot ID")
            seen.add(sid)
            result.append(dict(_row(shot, match[1], source_url, digest), period=group["period"]))
    return result
