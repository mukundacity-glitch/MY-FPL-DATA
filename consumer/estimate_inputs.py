"""Read a planning week from the hub. No squad, rankings or model selection."""
import argparse
import json

try:
    from .verify_forecast import finite, read_metrics, require
except ImportError:
    from verify_forecast import finite, read_metrics, require


def planning_inputs(directory, season, gameweek, *, now=None):
    receipt, doc = read_metrics(directory, season=season, gameweek=gameweek, now=now)
    sources = receipt["source_sha256"]
    events = {key for key in sources if key.startswith("event/")}
    require(events == {f"event/{gw}/live/" for gw in range(1, gameweek)},
            "History must cover only preceding gameweeks")
    players = []
    for row in doc["tables"]["player_gameweek"]:
        if row["gameweek"] != gameweek:
            continue
        complete = row["coverage"] == "complete"
        minutes = row["expected_minutes"] if complete else None
        points = row["analytical_xpts"] if complete else None
        goals = row["expected_goals"] if complete else None
        if complete:
            require(row["fixture_count"] > 0, "Missing player fixture")
            finite(goals, 0, 40 * row["fixture_count"])
        players.append(dict(player_id=row["player_id"], coverage=row["coverage"],
                            xpts=points, expected_minutes=minutes, expected_goals=goals,
                            xpts_per_minute=points / minutes if minutes else None))
    fixtures = [row for row in doc["tables"]["team_fixture"] if row["gameweek"] == gameweek]
    return dict(status="provisional", receipt=receipt, players=players, fixtures=fixtures)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory")
    parser.add_argument("--season", required=True)
    parser.add_argument("--gameweek", type=int, required=True)
    args = parser.parse_args()
    print(json.dumps(planning_inputs(args.directory, args.season, args.gameweek), allow_nan=False))
