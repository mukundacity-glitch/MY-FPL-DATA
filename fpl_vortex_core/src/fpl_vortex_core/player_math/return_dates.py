"""Parse official FPL news into per-fixture availability.

Return dates, suspension ends, vague windows and unknown returns are read
from the official news string. Availability is then evaluated against each
fixture kickoff. No player or club names are used.
"""
from datetime import date, datetime, timedelta, timezone
from math import isfinite
import re
import unicodedata

MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10,
    "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
UNAVAILABLE_STATUS = {"i", "s", "u", "n"}
WINDOW_DAY = {"early": 5, "mid": 15, "late": 25}
DATE_RE = re.compile(
    r"(?:expected back|return date|suspended until|back on|returns?)\s+"
    r"(?:on\s+)?(\d{1,2})\s+([A-Za-z]{3,9})(?:\s+(\d{2,4}))?",
    re.I,
)
WINDOW_RE = re.compile(
    r"(?:expected back|return date|suspended until|back)\s+"
    r"(early|mid|late)[-\s]+([A-Za-z]{3,9})(?:\s+(\d{2,4}))?",
    re.I,
)
UNKNOWN_RE = re.compile(r"unknown return date", re.I)
DEPARTED_RE = re.compile(
    r"joined|loan|departed|free agent|returned to|not included in squad",
    re.I,
)
SUSPENSION_RE = re.compile(r"suspend", re.I)


def _finite(value):
    return type(value) in (int, float) and isfinite(value)


def _clip01(value):
    return min(1.0, max(0.0, float(value)))


def parse_as_of(value):
    if isinstance(value, datetime):
        stamp = value
    elif isinstance(value, date):
        return value
    elif isinstance(value, str) and value:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        stamp = datetime.now(timezone.utc)
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.date()


def parse_kickoff(value):
    if isinstance(value, datetime):
        stamp = value
    elif isinstance(value, date) and not isinstance(value, datetime):
        return datetime(value.year, value.month, value.day, tzinfo=timezone.utc)
    elif isinstance(value, str) and value:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp


def _resolve_year(day, month, year, as_of):
    if year is not None:
        if year < 100:
            year += 2000
        return date(year, month, day)
    candidate = date(as_of.year, month, day)
    if candidate < as_of - timedelta(days=21):
        return date(as_of.year + 1, month, day)
    if candidate > as_of + timedelta(days=320):
        return date(as_of.year - 1, month, day)
    return candidate


def parse_news_return(news, as_of=None):
    """Return a structured parse of one official FPL news string."""
    as_of = parse_as_of(as_of)
    text = " ".join(str(news or "").split())
    result = dict(raw=text, kind="none", return_date=None, suspension=False,
                  unknown=False, departed=False)
    if not text:
        return result
    result["suspension"] = bool(SUSPENSION_RE.search(text))
    result["departed"] = bool(DEPARTED_RE.search(text))
    if UNKNOWN_RE.search(text):
        result.update(kind="unknown", unknown=True)
        return result
    window = WINDOW_RE.search(text)
    if window:
        month = MONTHS.get(window.group(2).lower())
        if month:
            day = WINDOW_DAY[window.group(1).lower()]
            year = int(window.group(3)) if window.group(3) else None
            result.update(kind="window",
                          return_date=_resolve_year(day, month, year, as_of).isoformat())
            return result
    dated = DATE_RE.search(text)
    if dated:
        month = MONTHS.get(dated.group(2).lower())
        day = int(dated.group(1))
        if month and 1 <= day <= 31:
            year = int(dated.group(3)) if dated.group(3) else None
            try:
                resolved = _resolve_year(day, month, year, as_of)
            except ValueError:
                return result
            result.update(kind="date", return_date=resolved.isoformat())
            return result
    if result["departed"]:
        result["kind"] = "departed"
    return result


def official_chance(player):
    chance = player.get("chance_of_playing_next_round")
    if _finite(chance):
        value = float(chance)
        if value > 1.0:
            value = value / 100.0
        return _clip01(value)
    status = str(player.get("status") or "a").lower().strip()
    return {"a": 1.0, "d": 0.75, "i": 0.0, "s": 0.0, "u": 0.0, "n": 0.0}.get(status, 0.75)


def doubt_decay(chance, steps):
    """Recover a short-term doubt toward a healthy baseline over 1-3 GWs."""
    chance = _clip01(chance)
    if steps <= 0:
        return chance
    healthy = 1.0
    # 25% -> ~0.59 -> ~0.81 -> 1.0; 75% recovers faster.
    recovery = (0.45, 0.75, 1.0)
    idx = min(steps, 3) - 1
    return _clip01(chance + (healthy - chance) * recovery[idx])


def injury_ramp(steps_after_return, absence_gws, suspension=False):
    if suspension:
        return 1.0
    if steps_after_return <= 0:
        if absence_gws >= 3:
            return 0.78
        if absence_gws >= 2:
            return 0.86
        return 0.92
    if steps_after_return == 1 and absence_gws >= 2:
        return 0.93
    return 1.0


def yellow_card_state(yellows, gameweek):
    if type(yellows) is not int or yellows < 0 or type(gameweek) is not int:
        return dict(yellows=yellows, cliff=False, banned=False, reset_gw=None)
    if gameweek < 19:
        return dict(yellows=yellows, cliff=yellows == 4, banned=yellows >= 5, reset_gw=19)
    if gameweek < 32:
        return dict(yellows=yellows, cliff=yellows == 9, banned=yellows >= 10, reset_gw=32)
    return dict(yellows=yellows, cliff=yellows >= 14 and yellows % 5 == 4,
                banned=yellows >= 15 and yellows % 5 == 0, reset_gw=None)


def yellow_availability_factor(yellows, gameweek, start_gameweek, card_probability=None,
                               status="a"):
    """Discount the GW after a cliff booking. Official status remains authoritative.

    A player already on five yellows who is listed as available has served the
    automatic ban; do not invent a second suspension from the card count alone.
    """
    state = yellow_card_state(yellows, start_gameweek)
    status = str(status or "a").lower().strip()
    if state["banned"] and status == "s" and gameweek == start_gameweek:
        return 0.0, "yellow_card_ban"
    if not state["cliff"]:
        return 1.0, None
    p_yellow = 0.12
    if _finite(card_probability):
        p_yellow = _clip01(card_probability)
    if gameweek == start_gameweek:
        return 1.0, "yellow_card_cliff"
    if gameweek == start_gameweek + 1:
        return _clip01(1.0 - 0.85 * p_yellow), "yellow_card_ban_risk"
    return 1.0, None


def fixture_availability(player, *, kickoff, as_of, start_gameweek, gameweek,
                         yellows=None, card_probability=None):
    """Availability for one player in one fixture."""
    status = str(player.get("status") or "a").lower().strip()
    chance = official_chance(player)
    parsed = parse_news_return(player.get("news"), as_of)
    kickoff_dt = parse_kickoff(kickoff)
    kickoff_day = kickoff_dt.date() if kickoff_dt else parse_as_of(as_of)
    as_of_day = parse_as_of(as_of)
    steps = 0
    if type(gameweek) is int and type(start_gameweek) is int:
        steps = max(0, gameweek - start_gameweek)
    breakdown = dict(
        status=status, official_chance=chance, news_kind=parsed["kind"],
        return_date=parsed["return_date"], suspension=parsed["suspension"] or status == "s",
        unknown_return=parsed["unknown"], departed=parsed["departed"] or status == "u",
        kickoff=kickoff_dt.isoformat() if kickoff_dt else None,
        ramp=1.0, doubt_decay_steps=steps, yellow_factor=1.0, yellow_reason=None,
    )
    if parsed["departed"] or status == "u":
        breakdown["availability"] = 0.0
        breakdown["reason"] = "departed_or_unavailable"
        return breakdown
    return_day = date.fromisoformat(parsed["return_date"]) if parsed["return_date"] else None
    if return_day is not None:
        if kickoff_day < return_day:
            breakdown["availability"] = 0.0
            breakdown["reason"] = "before_return_date"
            return breakdown
        absence = max(1, (return_day - as_of_day).days // 7)
        after = 0 if kickoff_day == return_day else max(0, (kickoff_day - return_day).days // 7)
        ramp = injury_ramp(after, absence, suspension=breakdown["suspension"])
        avail = ramp
        yellow_factor, yellow_reason = yellow_availability_factor(
            yellows, gameweek, start_gameweek, card_probability, status=status)
        avail *= yellow_factor
        breakdown.update(availability=_clip01(avail), ramp=ramp,
                         yellow_factor=yellow_factor, yellow_reason=yellow_reason,
                         reason="returned" if ramp >= 0.999 else "return_ramp")
        return breakdown
    if parsed["unknown"] or (status in UNAVAILABLE_STATUS and chance <= 0.0):
        breakdown["availability"] = 0.0
        breakdown["reason"] = "unknown_or_indefinite_absence"
        return breakdown
    if status == "d" or (0.0 < chance < 1.0):
        avail = doubt_decay(chance if chance > 0 else 0.75, steps)
        yellow_factor, yellow_reason = yellow_availability_factor(
            yellows, gameweek, start_gameweek, card_probability, status=status)
        avail *= yellow_factor
        breakdown.update(availability=_clip01(avail), yellow_factor=yellow_factor,
                         yellow_reason=yellow_reason, reason="doubt_decay")
        return breakdown
    yellow_factor, yellow_reason = yellow_availability_factor(
        yellows, gameweek, start_gameweek, card_probability, status=status)
    avail = 1.0 * yellow_factor
    if status in UNAVAILABLE_STATUS:
        avail = 0.0
    breakdown.update(availability=_clip01(avail), yellow_factor=yellow_factor,
                     yellow_reason=yellow_reason,
                     reason="available" if avail >= 0.999 else (yellow_reason or "status"))
    return breakdown


def fold_name(value):
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
