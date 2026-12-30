"""Non-blocking public team-news collector and FPL entity resolver.

Every HTTP call uses a short timeout. Unreachable, empty or malformed sources
are logged and skipped. Official FPL availability remains the authority.
"""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from math import isfinite
import logging
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

from ..player_math.return_dates import fold_name, parse_news_return

LOG = logging.getLogger(__name__)
TIMEOUT_SECONDS = 6
MAX_BYTES = 1_500_000
USER_AGENT = "Mozilla/5.0 (compatible; FPL-Data-team-news/1.0)"
SOURCES = (
    dict(id="fantasy_football_scout", url="https://www.fantasyfootballscout.co.uk/feed/",
         weight=0.72, kind="rss", tier="injury_table"),
    dict(id="bbc_sport_football", url="https://feeds.bbci.co.uk/sport/football/rss.xml",
         weight=0.58, kind="rss", tier="general"),
    dict(id="guardian_premier_league", url="https://www.theguardian.com/football/premierleague/rss",
         weight=0.55, kind="rss", tier="general"),
    dict(id="sky_sports_football", url="https://www.skysports.com/rss/12040",
         weight=0.60, kind="rss", tier="beat"),
)
INJURY_RE = re.compile(
    r"injur|doubt|fitness|knock|suspend|ban(?:ned)?|out of|ruled out(?! for offside)|sidelined|"
    r"hamstring|ankle|knee|thigh|groin|calf|unavailable|late test|team news|"
    r"setback|absent",
    re.I,
)
SEVERE_RE = re.compile(
    r"ruled out(?! for offside)|will miss|out for (?:the|several|weeks|months)|"
    r"sidelined|suspended|season[- ]ending|injury setback|significant injury",
    re.I,
)
DOUBT_RE = re.compile(r"doubt|fitness test|late test|knock|injury concern", re.I)
POSITIVE_RE = re.compile(
    r"passed fit|in contention|expected to start|back in training|returned to training",
    re.I,
)
MAX_DELTA = 0.22
MIN_HEALTHY_AVAIL = 0.35


def _finite(value):
    return type(value) in (int, float) and isfinite(value)


def fetch_url(url, *, timeout=TIMEOUT_SECONDS, opener=None):
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    open_fn = opener or urlopen
    with open_fn(request, timeout=timeout) as response:
        data = response.read(MAX_BYTES + 1)
    if not data or len(data) > MAX_BYTES:
        raise ValueError("empty_or_oversized_response")
    return data


def _local(tag):
    return tag.rsplit("}", 1)[-1] if tag else ""


def parse_rss_items(raw):
    items = []
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        text = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw)
        titles = re.findall(r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", text, re.I | re.S)
        descs = re.findall(r"<description>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</description>", text, re.I | re.S)
        for i, title in enumerate(titles[1:], 0):
            desc = descs[i + 1] if i + 1 < len(descs) else ""
            items.append(dict(title=unescape(re.sub("<[^>]+>", " ", title)).strip(),
                              summary=unescape(re.sub("<[^>]+>", " ", desc)).strip(),
                              timestamp=None))
        return items
    for node in root.iter():
        if _local(node.tag) != "item":
            continue
        title = summary = ""
        timestamp = None
        for child in list(node):
            name = _local(child.tag)
            value = unescape("".join(child.itertext())).strip()
            if name == "title":
                title = value
            elif name in ("description", "summary"):
                summary = re.sub("<[^>]+>", " ", value)
            elif name in ("pubDate", "updated", "published"):
                try:
                    timestamp = parsedate_to_datetime(value).astimezone(timezone.utc).isoformat()
                except (TypeError, ValueError, OverflowError):
                    timestamp = value or None
        if title or summary:
            items.append(dict(title=title, summary=summary, timestamp=timestamp))
    return items


def build_name_index(roster, teams=None):
    teams = teams or []
    club_names = {}
    for team in teams:
        tid = team.get("id", team.get("team_id"))
        labels = [team.get("name"), team.get("short_name"), team.get("team_name")]
        club_names[tid] = {fold_name(x) for x in labels if x}
    by_full = {}
    by_web = {}
    by_last = {}
    players = []
    for player in roster or []:
        pid = player.get("player_id", player.get("id"))
        team_id = player.get("team_id", player.get("team"))
        web = player.get("player_name") or player.get("web_name") or ""
        first = player.get("first_name") or ""
        second = player.get("second_name") or ""
        known = player.get("known_name") or ""
        full = (first + " " + second).strip()
        record = dict(player_id=pid, team_id=team_id, web=fold_name(web),
                      full=fold_name(full), last=fold_name(second or web),
                      known=fold_name(known), clubs=club_names.get(team_id, set()))
        players.append(record)
        if record["full"]:
            by_full.setdefault(record["full"], []).append(record)
        if record["web"]:
            by_web.setdefault(record["web"], []).append(record)
        if record["known"]:
            by_web.setdefault(record["known"], []).append(record)
        if record["last"]:
            by_last.setdefault(record["last"], []).append(record)
    return dict(players=players, by_full=by_full, by_web=by_web, by_last=by_last,
                club_names=club_names)


def _club_hits(text, index):
    folded = fold_name(text)
    hits = set()
    for team_id, names in index["club_names"].items():
        if any(name and name in folded for name in names):
            hits.add(team_id)
    return hits


def resolve_mention(name, text, index):
    folded = fold_name(name)
    if not folded:
        return dict(status="unresolved", reason="empty_name")
    clubs = _club_hits(text, index)
    candidates = []
    for bucket in (index["by_full"], index["by_web"], index["by_last"]):
        if folded in bucket:
            candidates = list(bucket[folded])
            break
    if not candidates:
        # Try last token as surname.
        last = folded.split()[-1]
        candidates = list(index["by_last"].get(last) or [])
        if len(folded.split()) >= 2:
            full_hits = index["by_full"].get(folded) or []
            if full_hits:
                candidates = list(full_hits)
    uniq = {c["player_id"]: c for c in candidates}
    candidates = list(uniq.values())
    if clubs:
        club_matched = [c for c in candidates if c["team_id"] in clubs]
        if club_matched:
            candidates = club_matched
    if len(candidates) == 1:
        return dict(status="resolved", player_id=candidates[0]["player_id"],
                    team_id=candidates[0]["team_id"])
    if not candidates:
        return dict(status="unresolved", reason="no_match")
    return dict(status="unresolved", reason="ambiguous_name")


def _severity(text):
    if not INJURY_RE.search(text) and not POSITIVE_RE.search(text):
        return None, 0.0
    if SEVERE_RE.search(text):
        return "high", 1.0
    if DOUBT_RE.search(text):
        return "medium", 0.55
    if POSITIVE_RE.search(text) and not INJURY_RE.search(text):
        return "positive", -0.35
    if INJURY_RE.search(text):
        return "low", 0.30
    return None, 0.0


def _candidate_names(text, index):
    folded = fold_name(text)
    found = []
    seen = set()
    for record in index["players"]:
        for key in (record["full"], record["web"], record["known"]):
            if key and len(key) >= 4 and key in folded and key not in seen:
                found.append(key)
                seen.add(key)
                break
        else:
            last = record["last"]
            if last and len(last) >= 5 and re.search(r"\b" + re.escape(last) + r"\b", folded):
                if last not in seen:
                    found.append(last)
                    seen.add(last)
    return found


def recency_weight(timestamp, as_of=None):
    if not timestamp:
        return 0.75
    try:
        stamp = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00"))
    except ValueError:
        return 0.75
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    now = as_of or datetime.now(timezone.utc)
    if isinstance(now, str):
        now = datetime.fromisoformat(now.replace("Z", "+00:00"))
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    hours = max(0.0, (now - stamp).total_seconds() / 3600.0)
    return max(0.25, 0.5 ** (hours / 72.0))


def collect_team_news(roster, teams=None, *, sources=None, fetch=None, as_of=None,
                      timeout=TIMEOUT_SECONDS):
    """Collect public team-news. Never raises to the forecast caller."""
    fetch = fetch or fetch_url
    sources = sources or SOURCES
    index = build_name_index(roster, teams)
    signals = []
    diagnostics = []
    unresolved = []
    for source in sources:
        try:
            raw = fetch(source["url"], timeout=timeout)
            items = parse_rss_items(raw if isinstance(raw, (bytes, bytearray)) else str(raw).encode())
        except (HTTPError, URLError, TimeoutError, ValueError, OSError) as exc:
            LOG.warning("Team-news source %s unavailable: %s", source["id"], exc)
            diagnostics.append(dict(source=source["id"], status="unavailable",
                                    reason=type(exc).__name__))
            continue
        except Exception as exc:  # pragma: no cover - defensive non-blocking path
            LOG.warning("Team-news source %s failed: %s", source["id"], exc)
            diagnostics.append(dict(source=source["id"], status="unavailable",
                                    reason=type(exc).__name__))
            continue
        used = 0
        for item in items:
            text = (item.get("title") or "") + " " + (item.get("summary") or "")
            if not INJURY_RE.search(text) and not POSITIVE_RE.search(text):
                continue
            parsed = parse_news_return(text, as_of)
            folded = fold_name(text)
            for name in _candidate_names(text, index):
                idx = folded.find(name)
                window = folded if idx < 0 else folded[max(0, idx - 70): idx + len(name) + 90]
                severity, weight = _severity(window)
                if not severity:
                    continue
                resolved = resolve_mention(name, text, index)
                if resolved["status"] == "resolved":
                    clubs = _club_hits(text, index)
                    player = next((p for p in index["players"]
                                   if p["player_id"] == resolved["player_id"]), None)
                    surname_only = " " not in name
                    if surname_only and player and player["team_id"] not in clubs:
                        resolved = dict(status="unresolved", reason="surname_without_club")
                if resolved["status"] != "resolved":
                    unresolved.append(dict(name=name, source=source["id"],
                                           reason=resolved.get("reason"),
                                           headline=item.get("title")))
                    continue
                recency = recency_weight(item.get("timestamp"), as_of)
                confidence = min(1.0, source["weight"] * recency)
                delta = -weight * 0.18 * confidence
                if severity == "positive":
                    delta = 0.06 * confidence
                signals.append(dict(
                    player_id=resolved["player_id"], source=source["id"],
                    headline_or_issue=item.get("title") or item.get("summary"),
                    severity=severity, confidence=round(confidence, 4),
                    timestamp=item.get("timestamp"),
                    expected_return=parsed.get("return_date"),
                    delta_start_prob=round(delta, 4),
                ))
                used += 1
        diagnostics.append(dict(source=source["id"], status="ok", items=len(items),
                                signals=used))
    return dict(status="ok" if any(d.get("status") == "ok" for d in diagnostics) else "offline",
                signals=signals, diagnostics=diagnostics, unresolved=unresolved[:40])


def blend_player_signals(signals, *, official_status="a", official_availability=1.0):
    grouped = {}
    for signal in signals or []:
        grouped.setdefault(signal["player_id"], []).append(signal)
    blended = {}
    for pid, rows in grouped.items():
        # Independent combination of discounts; positives add mildly.
        remain = 1.0
        boost = 0.0
        for row in rows:
            delta = float(row.get("delta_start_prob") or 0.0)
            if delta < 0:
                remain *= (1.0 + max(-MAX_DELTA, delta))
            else:
                boost += min(0.08, delta)
        factor = min(1.08, max(1.0 - MAX_DELTA, remain + boost))
        status = str(official_status or "a").lower()
        avail = official_availability if _finite(official_availability) else 1.0
        if status == "a" and avail >= 0.999:
            factor = max(factor, MIN_HEALTHY_AVAIL)
            if factor <= 0.0:
                factor = MIN_HEALTHY_AVAIL
        blended[pid] = dict(factor=factor, signals=rows,
                            delta_start_prob=factor - 1.0)
    return blended
