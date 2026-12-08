"""Capture a minimal, read-only official FPL team snapshot for the shadow engine."""

from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import gzip
from hashlib import sha256
import json
import re
from urllib.request import Request, urlopen

from .point_in_time import instant

BASE = "https://fantasy.premierleague.com/api/"
ROUTES = ("bootstrap-static/", "fixtures/")
FIXTURE_FIELDS = ("id", "event", "team_h", "team_a", "team_h_score", "team_a_score",
                  "kickoff_time", "finished", "started")


def _json_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def fetch(route, *, timeout=15):
    """Return original response bytes and a conservative independently observed source time."""
    if route not in ROUTES and not re.fullmatch(r"event/(?:[1-9]|[12][0-9]|3[0-8])/live/",route):
        raise ValueError("Unsupported official FPL source")
    request = Request(BASE + route, headers={"User-Agent": "FPL Vortex shadow research"})
    with urlopen(request, timeout=timeout) as response:
        if response.geturl() != BASE + route:
            raise ValueError("Unexpected official FPL redirect")
        raw = response.read(8_000_001)
        observed = datetime.now(timezone.utc)
        origin = instant(parsedate_to_datetime(response.headers["Date"]).isoformat())
        age = int(response.headers.get("Age", "0"))
    if (not raw or len(raw) > 8_000_000 or not 0 <= age <= 1800 or abs((observed-origin).total_seconds()) > 1800):
        raise ValueError("Bad or stale official FPL source")
    source = min(origin, observed - timedelta(seconds=age))
    return raw, observed, source


def capture(*, load=fetch):
    inputs = {}
    for route in ROUTES:
        raw, received, as_of = load(route)
        if as_of > received or received - as_of > timedelta(minutes=30):
            raise ValueError("Invalid or stale official FPL feed clock")
        inputs[route] = (json.loads(raw), received, as_of, sha256(raw).hexdigest())
    boot, time1, stamp1, digest1 = inputs["bootstrap-static/"]
    fixtures, time2, stamp2, digest2 = inputs["fixtures/"]
    if abs(time1 - time2) > timedelta(minutes=4):
        raise ValueError("Official FPL observations are too far apart")
    end = max(time1, time2)
    source_time = min(stamp1, stamp2)
    events = [dict(id=e["id"], deadline_time=e["deadline_time"], is_next=e["is_next"],
                   finished=e["finished"], data_checked=e["data_checked"]) for e in boot["events"]]
    rounds = {e["id"]: e for e in events}
    teams = [dict(id=t["id"], code=t["code"], name=t["name"], short_name=t["short_name"]) for t in boot["teams"]]
    if sorted(rounds) != list(range(1,39)) or len(events) != 38 or len({t["id"] for t in teams}) != 20:
        raise ValueError("Incomplete official season schedule or team roster")
    targets = [e["id"] for e in events if e["is_next"] is True]
    if len(targets) > 1:
        raise ValueError("Official FPL has multiple next gameweeks")
    next_gw = targets[0] if targets else None
    through = 0
    for gw in range(1,39):
        if rounds[gw]["finished"] is not True or rounds[gw]["data_checked"] is not True:
            break
        through = gw
    first_season_year = instant(rounds[1]["deadline_time"]).year
    actual = []
    for fixture in fixtures:
        safe = {key: fixture[key] for key in FIXTURE_FIELDS}
        safe["stats"] = [dict(identifier="red_cards", h=stat["h"], a=stat["a"])
                         for stat in fixture["stats"] if stat["identifier"] == "red_cards"]
        actual.append(safe)
    capture = dict(schema_version=1, source_kind="official_team_feed",
                   generated_at=end.isoformat(), source_snapshot_at=source_time.isoformat(),
                   through_gameweek=through, next_gameweek=next_gw,
                   period={"season": f"{first_season_year}-{(first_season_year+1)%100:02}"},
                   bootstrap={"events": events, "teams": teams}, fixtures=actual,
                   sources={
                       "bootstrap": {"url": BASE + ROUTES[0], "sha256": digest1, "as_of": stamp1.isoformat()},
                       "fixtures": {"url": BASE + ROUTES[1], "sha256": digest2, "as_of": stamp2.isoformat()},
                   })
    return gzip.compress(_json_bytes(capture), mtime=0), capture
