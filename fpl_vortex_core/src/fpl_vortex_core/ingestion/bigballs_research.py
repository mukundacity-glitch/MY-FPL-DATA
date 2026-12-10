"""Offline adapter for authorized BigBallsData post-match snapshots, never forecasts.

Schema: https://bigballsdata.com/openapi.json (GET /v1/matches/{id}/statistics).
No network, registration, paid xG, storage, or automatic production ingestion.
Caller must bind a provider match ID, collection time and verified usage rights.
"""
from datetime import datetime, timezone

COUNTS = ("shots_on_target", "shots_off_target", "total_shots", "blocked_shots",
          "shots_inside_box", "shots_outside_box", "fouls", "corner_kicks",
          "offsides", "yellow_cards", "red_cards", "goalkeeper_saves",
          "total_passes", "accurate_passes")


def parse_free_statistics(payload, *, match_id, observed_at, rights_verified=False):
    """Return observed team lines; missing sides/counts are not zeros."""
    if rights_verified is not True:
        raise ValueError("provider usage rights must be verified")
    if not isinstance(match_id, str) or not match_id.strip():
        raise ValueError("provider match_id required")
    if not isinstance(observed_at, datetime) or observed_at.utcoffset() is None:
        raise ValueError("timezone-aware observed_at required")
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict) or not {"home", "away"} <= data.keys():
        raise ValueError("expected data.home and data.away")
    rows = []
    seen = set()
    for side in ("home", "away"):
        team = data[side]
        if team is None:
            continue
        if not isinstance(team, dict):
            raise ValueError("invalid team")
        ident = team.get("team_id")
        if type(ident) not in (str, int) or not str(ident).strip() or str(ident) in seen:
            raise ValueError("missing or duplicate provider team_id")
        seen.add(str(ident))
        counts = {key: team.get(key) for key in COUNTS}
        if any(x is not None and (type(x) is not int or x < 0) for x in counts.values()):
            raise ValueError("invalid post-match count")
        if not any(x is not None for x in counts.values()):
            continue
        rows.append(dict(source="bigballsdata", match_id=match_id, side=side,
                         team_id=str(ident), observed_at=observed_at.astimezone(timezone.utc).isoformat(),
                         **counts))
    if not rows:
        raise ValueError("no free team counts available")
    return rows
