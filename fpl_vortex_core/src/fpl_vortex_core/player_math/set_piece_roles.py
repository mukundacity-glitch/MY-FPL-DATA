"""Structured set-piece roles from official FPL orders plus optional overrides.

Penalty and set-piece xG already enter the selected forecast through the
incumbent penalty-taker and set-piece role features. Overrides reallocate
team penalty xG only when a verified mid-season role change is supplied, so
duties are not double-counted.
"""
from math import isfinite
from pathlib import Path
import json

PENALTY_SHARE = {1: 0.86, 2: 0.11, 3: 0.03}


def _finite(value):
    return type(value) in (int, float) and isfinite(value)


def _order(value):
    if value in (None, "", 0):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def load_overrides(path=None, *, root=None):
    if path is None:
        root = Path(root) if root is not None else Path(__file__).resolve().parents[4]
        path = root / "configs" / "set_piece_overrides.json"
    path = Path(path)
    if not path.is_file():
        return dict(status="missing_offline_fallback", overrides=[])
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return dict(status="unreadable_offline_fallback", overrides=[])
    rows = []
    for row in doc.get("overrides") or []:
        if not isinstance(row, dict) or type(row.get("player_id")) is not int:
            continue
        rows.append(row)
    return dict(status="loaded" if rows else "no_overrides", overrides=rows)


def structured_role(player, override=None):
    override = override or {}
    penalty = _order(override.get("penalty_order", player.get("penalties_order")))
    corners = _order(override.get("corner_fk_order",
                                  player.get("corners_and_indirect_freekicks_order")))
    direct = _order(override.get("direct_fk_order", player.get("direct_freekicks_order")))
    labels = []
    if penalty:
        labels.append(f"PEN{penalty}")
    if direct:
        labels.append(f"DFK{direct}")
    if corners:
        labels.append(f"COR{corners}")
    role = "|".join(labels) if labels else "NONE"
    return dict(
        set_piece_role=role,
        penalty_order=penalty,
        corner_fk_order=corners,
        direct_freekick_order=direct,
        set_piece_source="override" if override else "official_bootstrap",
        penalties=bool(penalty == 1),
        corners=bool(corners == 1),
        direct_freekicks=bool(direct == 1),
    )


def apply_roles_to_roster(roster, overrides=None):
    by_id = {row["player_id"]: row for row in (overrides or {}).get("overrides") or []}
    for player in roster:
        role = structured_role(player, by_id.get(player["player_id"]))
        player.update(role)
    return roster


def _penalty_share(order):
    if order is None:
        return 0.0
    return PENALTY_SHARE.get(int(order), 0.0)


def reallocate_penalty_xg(fixture_rows, roster):
    """Reallocate team penalty xG after a verified override. No double count."""
    roles = {p["player_id"]: p for p in roster}
    changed = [p for p in roster if p.get("set_piece_source") == "override"]
    if not changed:
        for row in fixture_rows:
            role = roles.get(row.get("player_id"), {})
            row["set_piece_role"] = role.get("set_piece_role", row.get("set_piece_role") or "NONE")
            row["penalty_order"] = role.get("penalty_order")
            row["corner_fk_order"] = role.get("corner_fk_order")
            row["direct_freekick_order"] = role.get("direct_freekick_order")
            row["set_piece_source"] = role.get("set_piece_source", "official_bootstrap")
        return fixture_rows
    by_team = {}
    for player in roster:
        by_team.setdefault(player["team_id"], []).append(player)
    for row in fixture_rows:
        role = roles.get(row.get("player_id"), {})
        row["set_piece_role"] = role.get("set_piece_role", row.get("set_piece_role") or "NONE")
        row["penalty_order"] = role.get("penalty_order")
        row["corner_fk_order"] = role.get("corner_fk_order")
        row["direct_freekick_order"] = role.get("direct_freekick_order")
        row["set_piece_source"] = role.get("set_piece_source", "official_bootstrap")
        team_players = by_team.get(row.get("team_id"), [])
        if not any(p.get("set_piece_source") == "override" for p in team_players):
            continue
        team_pen = row.get("team_penalty_projected_goals")
        old_pen = row.get("expected_penalty_goals")
        if not _finite(team_pen) or not _finite(old_pen):
            row["set_piece_adjustment"] = "unavailable_missing_penalty_xg"
            continue
        weights = []
        for player in team_players:
            appear = 1.0
            weights.append((player["player_id"], _penalty_share(player.get("penalty_order"))))
        total = sum(w for _, w in weights)
        share = 0.0
        if total > 0:
            share = next((w / total for pid, w in weights if pid == row.get("player_id")), 0.0)
        appear = row.get("appearance_probability")
        scale = float(appear) if _finite(appear) else 1.0
        new_pen = float(team_pen) * share * scale
        delta = new_pen - float(old_pen)
        row["expected_penalty_goals"] = new_pen
        if _finite(row.get("expected_nonpenalty_goals")):
            row["expected_goals"] = float(row["expected_nonpenalty_goals"]) + new_pen
        elif _finite(row.get("expected_goals")):
            row["expected_goals"] = max(0.0, float(row["expected_goals"]) + delta)
        position = row.get("position") or "MID"
        goal_pts = {"GK": 6, "GKP": 6, "DEF": 6, "MID": 5, "FWD": 4}.get(position, 4)
        if _finite(row.get("goal_points")):
            row["goal_points"] = max(0.0, float(row["goal_points"]) + delta * goal_pts)
        row["set_piece_adjustment"] = "penalty_xg_reallocated_from_override"
        row["penalty_xg_delta"] = delta
    return fixture_rows
