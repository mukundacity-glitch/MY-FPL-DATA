"""Resolve Day 3 images against the CURRENT official FPL roster.
No archive, guessed identity, placeholder or silent missing-image fallback.
Run from the pinned MY-FPL-DATA consumer checkout.
"""
import hashlib
import io
import json
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlparse
from datetime import datetime, timezone

FPL = "https://fantasy.premierleague.com/api/bootstrap-static/"
CDN = "https://resources.premierleague.com"

def get(url, accept, limit):
    request = Request(url, headers={"User-Agent": "FPLVortex/1.0", "Accept": accept})
    with urlopen(request, timeout=25) as response:
        if urlparse(response.geturl()).netloc != urlparse(url).netloc:
            raise ValueError("Unexpected asset redirect")
        data = response.read(limit + 1)
    if not data or len(data) > limit:
        raise ValueError("Empty or oversized response")
    return data

def png(data, minimum):
    from PIL import Image
    with Image.open(io.BytesIO(data)) as src:
        src.load()
        if src.format != "PNG" or min(src.size) < minimum:
            raise ValueError("Invalid or low-resolution PNG")
        if src.width > 4096 or src.height > 4096:
            raise ValueError("Oversized image dimensions")
        rgba = src.convert("RGBA")
        lo, hi = rgba.getchannel("A").getextrema()
        if lo == hi or hi == 0:
            raise ValueError("Image lacks a visible transparent cutout")
        return rgba.size

def resolve(doc, receipt, observations, root, output, config, fetch=get):
    from concurrent.futures import ThreadPoolExecutor
    import cairosvg
    root, output = Path(root).resolve(), Path(output).resolve()
    if not output.is_relative_to(root):
        raise ValueError("Asset output must be inside consumer workspace")
    current = json.loads(fetch(FPL, "application/json", 12_000_000))
    next_events = [e for e in current["events"] if e["is_next"]]
    if len(next_events) != 1 or next_events[0]["id"] != receipt["start_gameweek"]:
        raise ValueError("Live asset roster gameweek mismatch")
    if datetime.fromisoformat(next_events[0]["deadline_time"].replace("Z","+00:00")) != datetime.fromisoformat(receipt["target_deadline"].replace("Z","+00:00")):
        raise ValueError("Live asset roster deadline mismatch")
    season = receipt["season"]
    start_year = int(season[:4])
    if datetime.fromisoformat(current["events"][0]["deadline_time"].replace("Z","+00:00")).year != start_year:
        raise ValueError("Live asset roster season mismatch")
    live = {p["id"]: p for p in current["elements"]}
    teams = {t["id"]: t for t in current["teams"]}
    obs = {p["player_id"]: p for p in observations}
    namespace = config["cdn_namespace"]
    if not namespace.isascii() or not namespace.isalnum():
        raise ValueError("Invalid official CDN namespace")
    cache = output / season
    cache.mkdir(parents=True, exist_ok=True)
    def save(url, name, minimum, svg=False):
        # Refresh from live CDN every edition; never trust a previous season cache.
        raw = fetch(url, "image/svg+xml" if svg else "image/png", 8_000_000)
        if svg:
            # No external entities/unsafe SVG expansion.
            raw = cairosvg.svg2png(bytestring=raw, output_width=512, output_height=512, unsafe=False)
        width, height = png(raw, minimum)
        target = cache / name
        temp = target.with_suffix(".tmp")
        temp.write_bytes(raw)
        temp.replace(target)
        return {"path": target.relative_to(root).as_posix(), "url": url,
                "sha256": hashlib.sha256(raw).hexdigest(), "width": width, "height": height}
    source_teams = {t["id"]: t for t in doc["teams"]}
    def badge(tid):
        code = teams[tid]["code"]
        if source_teams[tid]["code"] != code:
            raise ValueError(f"Team identity mismatch: {tid}")
        return tid, save(f"{CDN}/{namespace}/badges/{code}.svg", f"club-{tid}-{code}.png", 256, True)
    def player(row):
        pid, code, tid = (row[k] for k in ("player_id","player_code","team_id"))
        p = live[pid]
        if p["code"] != code or p["team"] != tid or p.get("has_temporary_code"):
            raise ValueError(f"Unverified current player identity: {pid}")
        if obs[pid]["player_code"] != code or obs[pid]["team_id"] != tid:
            raise ValueError(f"Observation identity mismatch: {pid}")
        # The official photo filename is independently checked against the current feed.
        if Path(str(p["photo"])).stem.lstrip("p") != str(code):
            raise ValueError(f"Unexpected photo identity: {pid}")
        return pid, save(f"{CDN}/{namespace}/photos/players/250x250/{code}.png", f"player-{pid}-{code}.png", 200)
    with ThreadPoolExecutor(max_workers=8) as pool:
        badges = dict(pool.map(badge, sorted({p["team_id"] for p in doc["roster"]})))
        players = dict(pool.map(player, doc["roster"]))
    records = {p["player_id"]: {"cutout":players[p["player_id"]], "crest":badges[p["team_id"]]} for p in doc["roster"]}
    return {"season":season, "gameweek":receipt["start_gameweek"], "verified_at":datetime.now(timezone.utc).isoformat(),
            "players":records, "player_count":len(players), "club_count":len(badges)}
