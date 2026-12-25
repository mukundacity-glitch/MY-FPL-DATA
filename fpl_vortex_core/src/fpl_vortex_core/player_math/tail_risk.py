"""Yellow-card suspension cliffs and explicit GK/card/own-goal tails."""
from math import isfinite

# Premier League accumulation: 5 yellows before the 19th league fixture,
# 10 yellows before the 32nd. The cliff is one booking short of the ban.
CLIFF_GW19 = 4
CLIFF_GW32 = 9
BAN_GW19 = 5
BAN_GW32 = 10


def _finite(value):
    return type(value) in (int, float) and isfinite(value)


def season_yellow_cards(history, player_code, season):
    total = 0
    found = False
    for row in history or []:
        if row.get("player_code") != player_code:
            continue
        if season and row.get("season_label") not in (None, season):
            continue
        cards = row.get("yellow_cards")
        if type(cards) is int and cards >= 0:
            total += cards
            found = True
    return total if found else None


def cliff_state(yellows, gameweek):
    if yellows is None or type(gameweek) is not int:
        return dict(yellow_card_cliff="unavailable", suspension_risk_next=None,
                    yellow_cards_season=yellows)
    if gameweek < 19 and yellows >= BAN_GW19:
        cliff = "gw19_threshold_reached"
    elif gameweek < 19 and yellows == CLIFF_GW19:
        cliff = "one_from_gw19_ban"
    elif gameweek < 32 and yellows >= BAN_GW32:
        cliff = "gw32_threshold_reached"
    elif gameweek < 32 and yellows == CLIFF_GW32:
        cliff = "one_from_gw32_ban"
    else:
        cliff = "none"
    return dict(yellow_card_cliff=cliff, yellow_cards_season=yellows)


def apply_tail_risks(player_rows, roster, history, *, season, gameweek):
    by_id = {p["player_id"]: p for p in roster}
    code_by_id = {p["player_id"]: p.get("player_code") for p in roster}
    for row in player_rows:
        player = by_id.get(row.get("player_id"), {})
        yellows = season_yellow_cards(history, code_by_id.get(row.get("player_id")), season)
        state = cliff_state(yellows, row.get("gameweek") or gameweek)
        card_p = row.get("card_probability")
        p_yellow = float(card_p) if _finite(card_p) else None
        risk = None
        if p_yellow is not None and state["yellow_card_cliff"] in (
                "one_from_gw19_ban", "one_from_gw32_ban"):
            risk = p_yellow
        elif state["yellow_card_cliff"] in ("gw19_threshold_reached", "gw32_threshold_reached"):
            risk = 1.0
        row.update(state)
        row["suspension_risk_next"] = risk
        row["p_yellow_card"] = p_yellow
        row["p_red_card"] = None
        if _finite(row.get("negative_event_deductions")) and _finite(row.get("appearance_probability")):
            # Keep the published card tail explicit without inventing a red-card rate.
            row["card_tail_status"] = "yellow_from_card_probability"
        else:
            row["card_tail_status"] = "unavailable"
        if (row.get("position") in ("GK", "GKP")):
            row["gk_save_point_tail"] = row.get("goalkeeper_three_plus_saves_probability")
            row["gk_save_points"] = row.get("save_points")
        else:
            row["gk_save_point_tail"] = 0.0
            row["gk_save_points"] = 0.0
        row["own_goal_tail"] = None
        if player.get("status") == "s":
            row["suspension_risk_next"] = 1.0
            row["yellow_card_cliff"] = "already_suspended"
    return player_rows
