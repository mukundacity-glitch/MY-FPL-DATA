"""Multi-GW availability, return ramps and teammate role redistribution.

The selected forecast currently applies official next-round availability to
every remaining fixture. This pipeline re-evaluates availability from official
news and kickoff times, restores returning players, and promotes same-position
replacements while conserving team starter totals.
"""
from collections import defaultdict
from math import isfinite

from ..ingestion.team_news import blend_player_signals, collect_team_news
from .return_dates import fixture_availability, official_chance, parse_as_of

GOAL_POINTS = {"GK": 6, "GKP": 6, "DEF": 6, "MID": 5, "FWD": 4}
BASE_FIELDS = (
    "start_probability", "appearance_probability", "sixty_minute_probability",
    "expected_minutes", "availability_probability", "expected_goals",
    "expected_assists", "expected_nonpenalty_goals", "expected_penalty_goals",
    "goal_points", "assist_points", "fixture_expected_points", "analytical_xpts",
    "appearance_points", "clean_sheet_points", "clean_sheet_earning_probability",
    "goals_conceded_deduction", "save_points", "penalty_save_points",
    "defcon_points", "negative_event_deductions", "bonus_points",
    "penalty_taker_probability",
)
POSITION_STARTERS = {"GK": 1.0, "GKP": 1.0, "DEF": 4.0, "MID": 4.0, "FWD": 2.0}
OUTFIELD_STARTERS = 10.0


def _finite(value):
    return type(value) in (int, float) and isfinite(value)


def _num(value, default=0.0):
    return float(value) if _finite(value) else default


def _clip01(value):
    return min(1.0, max(0.0, float(value)))


def _position(row, player=None):
    pos = (row or {}).get("position") or (player or {}).get("position") or "MID"
    return "GK" if pos == "GKP" else pos


def team_match_count(roster, metadata=None):
    starts = [_num(p.get("starts")) for p in roster or []]
    inferred = int(max(starts) if starts else 0)
    settled = (metadata or {}).get("settled_history_gameweeks") or []
    if isinstance(settled, list) and settled:
        inferred = max(inferred, len(settled), max(int(g) for g in settled if type(g) is int))
    review = (metadata or {}).get("review_gameweek")
    if type(review) is int:
        inferred = max(inferred, review)
    return max(1, inferred)


def snapshot_base(row):
    if row.get("availability_base_expected_minutes") is not None or row.get("availability_pipeline_applied"):
        for key in BASE_FIELDS:
            base = row.get("availability_base_" + key)
            if base is not None or ("availability_base_" + key) in row:
                row[key] = base
        return row
    for key in BASE_FIELDS:
        if key in row:
            row["availability_base_" + key] = row.get(key)
    return row


def healthy_role(row, player, matches):
    base_avail = row.get("availability_base_availability_probability")
    if not _finite(base_avail):
        base_avail = official_chance(player or row)
    start = _num(row.get("availability_base_start_probability"), _num(row.get("start_probability")))
    appear = _num(row.get("availability_base_appearance_probability"),
                  _num(row.get("appearance_probability")))
    p60 = _num(row.get("availability_base_sixty_minute_probability"),
               _num(row.get("sixty_minute_probability")))
    minutes = _num(row.get("availability_base_expected_minutes"), _num(row.get("expected_minutes")))
    if base_avail > 1e-9:
        return dict(start=_clip01(start / base_avail), appear=_clip01(appear / base_avail),
                    p60=_clip01(p60 / base_avail), minutes=min(90.0, minutes / base_avail),
                    source="model_unscaled")
    starts = _num((player or {}).get("starts"))
    season_minutes = _num((player or {}).get("minutes"))
    start = _clip01(starts / matches) if matches else 0.0
    minutes = min(90.0, season_minutes / matches) if matches else 0.0
    appear = _clip01(max(start, minutes / 90.0))
    p60 = _clip01(min(appear, max(start * 0.92, minutes / 75.0 if minutes else 0.0)))
    return dict(start=start, appear=appear, p60=p60, minutes=minutes, source="season_usage")


def _apply_role(row, role, availability, news_factor=1.0):
    avail = _clip01(availability) * _clip01(news_factor) if news_factor <= 1.0 else _clip01(
        min(1.0, availability * news_factor))
    # News factor is applied to start probability more than raw availability.
    start = _clip01(role["start"] * availability * news_factor)
    appear = _clip01(max(start, role["appear"] * availability * min(1.0, news_factor + 0.04)))
    p60 = _clip01(min(start, role["p60"] * availability * news_factor))
    minutes = min(90.0, role["minutes"] * availability * news_factor)
    if appear <= 1e-12:
        start = p60 = minutes = 0.0
    start = min(start, appear)
    p60 = min(p60, start)
    row["availability_probability"] = _clip01(availability)
    row["start_probability"] = start
    row["appearance_probability"] = appear
    row["sixty_minute_probability"] = p60
    row["expected_minutes"] = minutes
    row["p_start"] = start
    row["p_appear"] = appear
    row["p_60+"] = p60
    _seed_attack_if_needed(row, minutes)
    return row


def _seed_attack_if_needed(row, minutes):
    old = _num(row.get("availability_base_expected_minutes"))
    if minutes <= 1e-12:
        for key in ("expected_goals", "expected_assists", "expected_nonpenalty_goals",
                    "expected_penalty_goals", "goal_points", "assist_points",
                    "fixture_expected_points", "analytical_xpts", "appearance_points",
                    "clean_sheet_points", "bonus_points", "save_points",
                    "defcon_points"):
            if key in row:
                row[key] = 0.0
        return
    if old > 1e-12:
        scale = minutes / old
        for key in ("expected_goals", "expected_assists", "expected_nonpenalty_goals",
                    "expected_penalty_goals", "goal_points", "assist_points",
                    "save_points", "penalty_save_points", "defcon_points",
                    "bonus_points", "negative_event_deductions",
                    "goals_conceded_deduction"):
            if _finite(row.get("availability_base_" + key)):
                row[key] = float(row["availability_base_" + key]) * scale
        return
    npxg = max(0.0, _num(row.get("npxg_per90")))
    xa = max(0.0, _num(row.get("xa_per90")))
    row["expected_nonpenalty_goals"] = npxg * minutes / 90.0
    row["expected_penalty_goals"] = _num(row.get("expected_penalty_goals"))
    row["expected_goals"] = row["expected_nonpenalty_goals"] + row["expected_penalty_goals"]
    row["expected_assists"] = xa * minutes / 90.0
    position = _position(row)
    row["goal_points"] = row["expected_goals"] * GOAL_POINTS.get(position, 4)
    row["assist_points"] = row["expected_assists"] * 3.0


def depth_score(player, row, matches):
    starts = _num((player or {}).get("starts"))
    minutes = _num((player or {}).get("minutes"))
    start_rate = starts / matches if matches else 0.0
    minute_rate = (minutes / matches) / 90.0 if matches else 0.0
    healthy = 1.0 if str((player or {}).get("status") or "a") == "a" else 0.35
    current_start = _num(row.get("start_probability"))
    bench = max(0.0, _num(row.get("appearance_probability")) - current_start)
    return (0.30 * start_rate + 0.25 * minute_rate + 0.20 * min(1.0, minutes / 900.0)
            + 0.15 * bench + 0.10 * healthy)


def _kickoff_index(team_rows):
    out = {}
    for row in team_rows or []:
        if row.get("fixture_id") is not None:
            out[row["fixture_id"]] = row.get("kickoff_time") or row.get("kickoff")
    return out


def _yellows(player, history):
    if type((player or {}).get("yellow_cards")) is int:
        return player["yellow_cards"]
    code = (player or {}).get("player_code")
    total = 0
    found = False
    for row in history or []:
        if row.get("player_code") != code:
            continue
        cards = row.get("yellow_cards")
        if type(cards) is int:
            total += cards
            found = True
    return total if found else None


def _redistribute_set_pieces(group, roster_by_id):
    ordered = {"penalty_order": [], "corner_fk_order": [], "direct_freekick_order": []}
    for row in group:
        player = roster_by_id.get(row.get("player_id")) or {}
        for key in ordered:
            order = row.get(key, player.get(key))
            if _finite(order) and int(order) > 0:
                ordered[key].append((int(order), row))
    for key, items in ordered.items():
        items.sort(key=lambda pair: pair[0])
        available = [row for _, row in items if _num(row.get("availability_probability")) > 0.05
                     and _num(row.get("expected_minutes")) > 1.0]
        for rank, row in enumerate(available, 1):
            row[key] = rank
        for _, row in items:
            if row not in available:
                row[key] = None
        if key == "penalty_order":
            weights = {1: 0.86, 2: 0.11, 3: 0.03}
            total = sum(weights.get(row.get("penalty_order") or 0, 0.0) for row in available)
            for row in group:
                share = weights.get(row.get("penalty_order") or 0, 0.0)
                row["penalty_taker_probability"] = (share / total) if total > 1e-12 else 0.0


def redistribute_team_fixture(group, roster_by_id, matches):
    """Promote same-position replacements and conserve starter sums."""
    benefits = []
    by_pos = defaultdict(list)
    for row in group:
        by_pos[_position(row, roster_by_id.get(row.get("player_id")))].append(row)
    for pos, rows in by_pos.items():
        target = POSITION_STARTERS.get(pos, 3.0)
        current = sum(_num(r.get("start_probability")) for r in rows)
        healthy_sum = 0.0
        for row in rows:
            player = roster_by_id.get(row.get("player_id")) or {}
            role = healthy_role(row, player, matches)
            healthy_sum += role["start"]
        target = min(target, max(healthy_sum, current))
        deficit = target - current
        if deficit <= 0.02:
            continue
        ranked = sorted(
            rows,
            key=lambda r: depth_score(roster_by_id.get(r.get("player_id")), r, matches),
            reverse=True)
        for row in ranked:
            if deficit <= 0.01:
                break
            avail = _num(row.get("availability_probability"), 1.0)
            if avail <= 0.05:
                continue
            room = max(0.0, min(1.0, avail) - _num(row.get("start_probability")))
            if room <= 0.01:
                continue
            take = min(room, deficit)
            old_start = _num(row.get("start_probability"))
            old_minutes = _num(row.get("expected_minutes"))
            new_start = _clip01(old_start + take)
            # Convert extra start probability into minutes using a starter template.
            template = 78.0 if pos != "GK" else 90.0
            new_minutes = min(90.0, old_minutes + take * template)
            appear = _clip01(max(_num(row.get("appearance_probability")), new_start,
                                 min(1.0, new_minutes / 70.0)))
            p60 = _clip01(min(new_start, max(_num(row.get("sixty_minute_probability")),
                                             new_start * 0.88)))
            row["start_probability"] = new_start
            row["appearance_probability"] = appear
            row["sixty_minute_probability"] = p60
            row["expected_minutes"] = new_minutes
            row["p_start"] = new_start
            row["p_appear"] = appear
            row["p_60+"] = p60
            _seed_attack_if_needed(row, new_minutes)
            deficit -= take
            benefits.append(dict(
                player_id=row.get("player_id"),
                reason="same_position_replacement",
                position=pos,
                start_prob_delta=round(new_start - old_start, 4),
                xmin_delta=round(new_minutes - old_minutes, 3),
            ))
    # Conserve GK ~1 and outfield ~10 without creating extra starters from nowhere.
    gk = [r for r in group if _position(r) == "GK"]
    gk_sum = sum(_num(r.get("start_probability")) for r in gk)
    if gk and gk_sum > 1.02:
        scale = 1.0 / gk_sum
        for row in gk:
            row["start_probability"] = _clip01(_num(row.get("start_probability")) * scale)
            row["p_start"] = row["start_probability"]
    outfield = [r for r in group if _position(r) != "GK"]
    out_sum = sum(_num(r.get("start_probability")) for r in outfield)
    if outfield and out_sum > OUTFIELD_STARTERS + 0.35:
        scale = OUTFIELD_STARTERS / out_sum
        for row in outfield:
            old = _num(row.get("start_probability"))
            row["start_probability"] = _clip01(old * scale)
            row["p_start"] = row["start_probability"]
            row["sixty_minute_probability"] = min(row["start_probability"],
                                                  _num(row.get("sixty_minute_probability")))
    _redistribute_set_pieces(group, roster_by_id)
    start_sum = sum(_num(r.get("start_probability")) for r in group)
    minutes_sum = sum(_num(r.get("expected_minutes")) for r in group)
    return dict(who_benefits=benefits, start_probability_sum=start_sum,
                expected_minutes_sum=minutes_sum,
                gk_start_sum=sum(_num(r.get("start_probability")) for r in gk),
                outfield_start_sum=sum(_num(r.get("start_probability")) for r in outfield))


def apply_availability_pipeline(doc, *, collect_news=True, news_collector=None, news_fetch=None):
    roster = doc.get("roster") or []
    fixtures = doc.get("tables", {}).get("player_fixture") or []
    team_rows = doc.get("tables", {}).get("team_fixture") or []
    metadata = doc.get("metadata") or {}
    as_of = metadata.get("calculated_at") or metadata.get("generated_at")
    start_gw = metadata.get("start_gameweek") or 1
    matches = team_match_count(roster, metadata)
    roster_by_id = {p["player_id"]: p for p in roster}
    kickoffs = _kickoff_index(team_rows)
    history = doc.get("player_history") or []
    news_report = dict(status="skipped", signals=[], diagnostics=[], unresolved=[])
    if collect_news:
        collector = news_collector or collect_team_news
        try:
            news_report = collector(roster, doc.get("teams") or [], fetch=news_fetch, as_of=as_of)
        except TypeError:
            try:
                news_report = collector(roster, doc.get("teams") or [])
            except Exception as exc:
                news_report = dict(status="offline", signals=[], diagnostics=[
                    dict(source="collector", status="unavailable", reason=str(exc))],
                    unresolved=[])
        except Exception as exc:
            news_report = dict(status="offline", signals=[], diagnostics=[
                dict(source="collector", status="unavailable", reason=str(exc))],
                unresolved=[])
    signals_by_player = {}
    for signal in news_report.get("signals") or []:
        signals_by_player.setdefault(signal.get("player_id"), []).append(signal)
    blended = {}
    for player in roster:
        pid = player.get("player_id")
        blended.update(blend_player_signals(
            signals_by_player.get(pid) or [],
            official_status=player.get("status") or "a",
            official_availability=official_chance(player)))
    who_benefits = []
    fixture_diag = []
    grouped = defaultdict(list)
    for row in fixtures:
        snapshot_base(row)
        player = roster_by_id.get(row.get("player_id")) or {}
        kickoff = row.get("kickoff_time") or kickoffs.get(row.get("fixture_id"))
        yellows = _yellows(player, history)
        parsed = fixture_availability(
            player, kickoff=kickoff, as_of=as_of, start_gameweek=start_gw,
            gameweek=row.get("gameweek"), yellows=yellows,
            card_probability=row.get("card_probability"))
        news = blended.get(row.get("player_id")) or {}
        news_factor = float(news.get("factor") or 1.0)
        status = str(player.get("status") or "a").lower()
        if status == "a" and parsed["availability"] >= 0.999:
            news_factor = max(news_factor, 0.35)
        role = healthy_role(row, player, matches)
        _apply_role(row, role, parsed["availability"], news_factor=news_factor)
        row["availability_breakdown"] = parsed
        row["news_signals"] = list(news.get("signals") or [])
        row["news_start_factor"] = news_factor
        row["availability_pipeline_applied"] = True
        grouped[(row.get("fixture_id"), row.get("team_id"))].append(row)
    for (fixture_id, team_id), group in grouped.items():
        diag = redistribute_team_fixture(group, roster_by_id, matches)
        diag.update(fixture_id=fixture_id, team_id=team_id)
        fixture_diag.append(diag)
        for item in diag["who_benefits"]:
            who_benefits.append(dict(item, fixture_id=fixture_id, team_id=team_id))
        for row in group:
            row["who_benefits"] = [b for b in diag["who_benefits"]
                                   if b.get("player_id") == row.get("player_id")]
    weekly = doc.get("tables", {}).get("player_gameweek") or []
    by_week = defaultdict(list)
    for row in fixtures:
        by_week[(row.get("player_id"), row.get("gameweek"))].append(row)
    for row in weekly:
        parts = by_week.get((row.get("player_id"), row.get("gameweek"))) or []
        if not parts or row.get("coverage") == "pending":
            continue
        if row.get("coverage") == "blank":
            continue
        row["availability_probability"] = min(_num(p.get("availability_probability"), 1.0) for p in parts)
        row["news_signals"] = parts[0].get("news_signals") or []
        row["availability_breakdown"] = parts[0].get("availability_breakdown")
        row["who_benefits"] = [b for p in parts for b in (p.get("who_benefits") or [])]
        row["expected_minutes"] = sum(_num(p.get("expected_minutes")) for p in parts)
        starts = [_num(p.get("start_probability")) for p in parts]
        row["start_any_probability"] = 1.0
        for value in starts:
            row["start_any_probability"] *= (1.0 - value)
        row["start_any_probability"] = 1.0 - row["start_any_probability"]
    doc.setdefault("metadata", {})["availability_pipeline"] = dict(
        applied=True, as_of=as_of, start_gameweek=start_gw, team_matches=matches,
        news_status=news_report.get("status"),
        news_diagnostics=news_report.get("diagnostics") or [],
        unresolved_mentions=len(news_report.get("unresolved") or []),
        signal_count=len(news_report.get("signals") or []),
        who_benefits_count=len(who_benefits),
        who_benefits=who_benefits[:40],
        fixtures=len(fixture_diag),
    )
    doc["metadata"]["news_signals"] = (news_report.get("signals") or [])[:80]
    return doc
