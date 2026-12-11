"""Strict Topic 3 manager and official media inputs (no forecast calculations).

Media URL conventions reused from dashboard.media_sources and Day 2's existing
official-code resolver. Only the current CDN namespace is admitted. No shirts,
legacy endpoints, guessed identities, or previously cached images.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import os
import requests
from PIL import Image
import cairosvg

API = "https://fantasy.premierleague.com/api/"
CDN = "https://resources.premierleague.com/premierleague25/"
HEADERS = {"User-Agent": "Mozilla/5.0 FPL-VORTEX", "Cache-Control": "no-cache"}


def media_sources(kind, code):
    code = int(code)
    if code <= 0:
        raise ValueError("Invalid official media code")
    if kind == "club":
        return [f"{CDN}badges/{code}.svg"]
    if kind == "player":
        return [f"{CDN}photos/players/{size}/{code}.png"
                for size in ("500x500", "250x250", "110x140")]
    raise ValueError("Unknown media kind")


def _json(route, *, cookie=None):
    headers = dict(HEADERS)
    if cookie:
        headers["Cookie"] = cookie
    try:
        response = requests.get(API + route, headers=headers, timeout=(5, 25),
                                allow_redirects=False)
        response.raise_for_status()
        if response.status_code != 200:
            raise ValueError("Unexpected FPL response")
        return response.json()
    except (requests.RequestException, ValueError):
        raise ValueError(f"Official FPL endpoint unavailable: {route}") from None


def _fetch_media(task, root, season):
    kind, code = task
    for url in media_sources(kind, code):
        for attempt in range(2):
            try:
                r = requests.get(url, headers=HEADERS, timeout=(5, 15),
                                 allow_redirects=False)
                if r.status_code != 200 or not 300 <= len(r.content) <= 2_000_000:
                    continue
                raw = r.content
                if url.endswith(".svg"):
                    raw = cairosvg.svg2png(bytestring=raw, output_width=256,
                                             output_height=256, unsafe=False)
                with Image.open(BytesIO(raw)) as im:
                    im.load()
                    if min(im.size) < 50:
                        continue
                    image = im.convert("RGBA")
                    if not image.getbbox():
                        continue
                path = root / f"{kind}-{code}.png"
                pending = path.with_suffix(".part")
                image.save(pending, format="PNG")
                pending.replace(path)
                return task, dict(file=str(path), source_url=url, season=season,
                                  code=code, kind=kind,
                                  sha256=sha256(path.read_bytes()).hexdigest(),
                                  checked_at=datetime.now(timezone.utc).isoformat())
            except (requests.RequestException, OSError, ValueError, SyntaxError):
                continue
    return task, None


def resolve_inputs(doc, receipt, manager_id, media_root):
    """Return strict current-roster media and authenticated current manager data.

    Cookie is passed only to the official FPL manager endpoint, not the CDN.
    Public previous-deadline picks cannot establish current FT or current squad.
    """
    bootstrap = _json("bootstrap-static/")
    events = bootstrap["events"]
    next_events = [e for e in events if e["is_next"]]
    if len(next_events) != 1:
        raise ValueError("Ambiguous active gameweek")
    event = next_events[0]
    season_start = min(int(e["deadline_time"][:4]) for e in events)
    season = f"{season_start}-{season_start + 1}"
    def instant(value):
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    if (event["id"] != receipt["start_gameweek"]
            or instant(event["deadline_time"]) != instant(receipt["target_deadline"])
            or datetime.now(timezone.utc) >= instant(event["deadline_time"])):
        raise ValueError("Live gameweek does not match forecast receipt")
    # Accept standard long/short season labels without accepting another year.
    if str(receipt["season"]) not in (season, f"{season_start}/{season_start+1}",
          f"{season_start}/{str(season_start+1)[-2:]}", f"{season_start}-{str(season_start+1)[-2:]}"):
        raise ValueError("Live season mismatch")
    players = {p["id"]: p for p in bootstrap["elements"]}
    teams = {t["id"]: t for t in bootstrap["teams"]}
    for t in doc["teams"]:
        if teams[t["id"]]["code"] != t["code"]:
            raise ValueError("Team code mismatch")
    for p in doc["roster"]:
        live = players[p["player_id"]]
        if (live["code"], live["team"]) != (p["player_code"], p["team_id"]):
            raise ValueError("Current player identity mismatch")
        if live.get("has_temporary_code"):
            raise ValueError(f"Temporary player code: {p['player_id']}")
    cookie = os.environ.get("FPL_SESSION_COOKIE")
    if not cookie:
        raise ValueError("Authenticated FPL_SESSION_COOKIE required for current squad, FT, bank and chips")
    entry = _json(f"entry/{int(manager_id)}/")
    if entry["id"] != manager_id:
        raise ValueError("Manager ID mismatch")
    private = _json(f"my-team/{int(manager_id)}/", cookie=cookie)
    picks = sorted(private["picks"], key=lambda p: p["position"])
    ids = [p["element"] for p in picks]
    if len(ids) != 15 or len(set(ids)) != 15 or set(ids) - {p["player_id"] for p in doc["roster"]}:
        raise ValueError("Current squad not fully matched to forecast roster")
    if [p["position"] for p in picks] != list(range(1, 16)):
        raise ValueError("Invalid manager pick positions")
    transfers = private["transfers"]
    limit, made, bank = transfers["limit"], transfers["made"], transfers["bank"]
    if any(type(v) is not int or v < 0 for v in (limit, made, bank)):
        raise ValueError("Cannot verify finite transfer allowance/bank")
    if not isinstance(private["chips"], list) or not private["chips"]:
        raise ValueError("No authenticated chip inventory")
    chips = private["chips"]
    active = [c["name"] for c in chips if c["status_for_entry"] == "active"]
    if len(active) > 1:
        raise ValueError("Ambiguous active chip")
    state = dict(verified=True, manager_id=manager_id, season=receipt["season"],
                 gameweek=event["id"], squad_player_ids=ids, picks=picks,
                 free_transfers=max(0, limit-made), bank_gbp_m=bank/10,
                 available_chips=[c["name"] for c in chips if c["status_for_entry"]=="available"],
                 active_chip=active[0] if active else None, chip_inventory=chips,
                 total_points=entry["summary_overall_points"],
                 overall_rank=entry["summary_overall_rank"],
                 checked_at=datetime.now(timezone.utc).isoformat(),
                 source="Official FPL authenticated my-team and current bootstrap-static")
    media, audit = resolve_media(doc, media_root, season)
    if audit["unresolved"]:
        raise ValueError("Unresolved current-CDN media: " + ", ".join(audit["unresolved"]))
    return state, media


def resolve_media(doc, media_root, season):
    """Audit real official images; only a complete result can enter a payload."""
    root = Path(media_root) / season
    root.mkdir(parents=True, exist_ok=True)
    tasks = sorted({("club", int(t["code"])) for t in doc["teams"]}
                   | {("player", int(p["player_code"])) for p in doc["roster"]
                      if not p.get("has_temporary_code")})
    temporary = [str(p["player_id"]) for p in doc["roster"] if p.get("has_temporary_code")]
    with ThreadPoolExecutor(max_workers=8) as pool:
        media = dict(pool.map(lambda task: _fetch_media(task, root, season), tasks))
    missing = [f"{kind}:{code}" for (kind, code), item in media.items() if item is None]
    missing += ["temporary-player-id:" + p for p in temporary]
    resolved = {task: item for task, item in media.items() if item is not None}
    player_count = sum(("player", int(p["player_code"])) in resolved
                       and not p.get("has_temporary_code") for p in doc["roster"])
    team_count = sum(("club", int(t["code"])) in resolved for t in doc["teams"])
    audit = dict(season=season, checked_at=datetime.now(timezone.utc).isoformat(),
                 players_total=len(doc["roster"]), players_resolved=player_count,
                 teams_total=len(doc["teams"]), teams_resolved=team_count,
                 unresolved=missing, legacy_fallback_count=0,
                 complete=(not missing and player_count==len(doc["roster"])
                           and team_count==len(doc["teams"])))
    return resolved, audit


def audit_live_media(media_root, report):
    """Independently verify every live FPL roster entry and team, not a forecast."""
    import json
    bootstrap = _json("bootstrap-static/")
    next_events = [e for e in bootstrap["events"] if e["is_next"]]
    if len(next_events) != 1:
        raise ValueError("Ambiguous active gameweek")
    year = min(int(e["deadline_time"][:4]) for e in bootstrap["events"])
    season = f"{year}-{year+1}"
    doc = dict(teams=bootstrap["teams"],
               roster=[dict(player_id=p["id"], player_code=p["code"],
                            has_temporary_code=bool(p.get("has_temporary_code")))
                       for p in bootstrap["elements"]])
    _, audit = resolve_media(doc, media_root, season)
    audit.update(gameweek=next_events[0]["id"], scope="official_live_bootstrap_roster",
                 season_provenance="current official bootstrap identity; CDN has no per-image season label")
    report = Path(report)
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(audit, indent=2), encoding="utf-8")
    return audit
