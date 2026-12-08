"""Official 2026/27 player points, per fixture. This is not an xPts/BPS model.

Inputs are official, attributed event counts, not estimates or team totals.
Call once per fixture (never on double-gameweek aggregates). The provider
adjudicates assists, penalty saves, clean sheets, goals conceded including
post-dismissal goals, and final bonus points. We do not invent those inputs.
DEF's defensive_contribution is CBIT; MID/FWD includes ball recoveries.
"""
from __future__ import annotations

from dataclasses import dataclass, fields

SEASON = "2026-27"
RULE_SOURCES = (
    "https://www.premierleague.com/en/news/2174909/fpl-basics-scoring",
    "https://www.premierleague.com/en/news/4361991/whats-new-in-202526-fantasy-defensive-contributions",
    "https://www.premierleague.com/en/news/4661029/fpl-rules-copilot",
    "https://fantasy.premierleague.com/help/faqs",
)


@dataclass(frozen=True)
class FixtureEvents:
    """Single fixture; every field is required. Zero means confirmed zero."""
    minutes: int
    goals_scored: int
    assists: int
    clean_sheets: int
    goals_conceded: int
    saves: int
    penalties_saved: int
    penalties_missed: int
    yellow_cards: int
    red_cards: int
    own_goals: int
    bonus: int
    defensive_contribution: int


def score_fixture(season: str, position: str, events: FixtureEvents) -> dict[str, int]:
    """Return point components; sum the values for the player's fixture score."""
    if season != SEASON:
        raise ValueError(f"unsupported season: {season!r}; expected {SEASON}")
    if position not in ("GKP", "DEF", "MID", "FWD"):
        raise ValueError(f"unsupported FPL position: {position!r}")
    if not isinstance(events, FixtureEvents):
        raise TypeError("supply complete single-fixture FixtureEvents")
    e = events
    for field in fields(e):
        value = getattr(e, field.name)
        if type(value) is not int or value < 0:
            raise ValueError(f"{field.name} must be a nonnegative integer")
    if (e.minutes > 90 or e.bonus > 3 or e.red_cards > 1 or e.yellow_cards > 2
            or (e.yellow_cards == 2 and not e.red_cards) or e.clean_sheets > 1):
        raise ValueError("invalid single-fixture minutes, discipline, clean sheet or bonus")
    if e.clean_sheets and (e.minutes < 60 or e.goals_conceded):
        raise ValueError("credited clean sheet inconsistent with minutes or attributed goals conceded")
    goals = {"GKP": 10, "DEF": 6, "MID": 5, "FWD": 4}
    clean_sheet = {"GKP": 4, "DEF": 4, "MID": 1, "FWD": 0}
    threshold = {"DEF": 10, "MID": 12, "FWD": 12}.get(position)
    return {
        "minutes": int(e.minutes > 0) + int(e.minutes >= 60),
        "goals_scored": e.goals_scored * goals[position],
        "assists": 3 * e.assists,
        "clean_sheets": e.clean_sheets * clean_sheet[position],
        "goals_conceded": -(e.goals_conceded // 2) if position in ("GKP", "DEF") else 0,
        # FPL also credits saves to an outfield player deputising as goalkeeper.
        "saves": e.saves // 3,
        "penalties_saved": 5 * e.penalties_saved,
        "penalties_missed": -2 * e.penalties_missed,
        "own_goals": -2 * e.own_goals,
        "yellow_cards": 0 if e.red_cards else -e.yellow_cards,
        "red_cards": -3 * e.red_cards,
        "bonus": e.bonus,
        "defensive_contribution": 2 if threshold and e.defensive_contribution >= threshold else 0,
    }
