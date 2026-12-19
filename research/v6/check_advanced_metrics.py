"""Score archived pre-deadline forecasts without admitting them to production."""

import argparse
from datetime import datetime
import gzip
from hashlib import sha256
import json
from math import fsum, isfinite, log
from pathlib import Path


METRICS = {
    "start": ("start_any_probability", "starts", 1),
    "haul_10": ("prob_10_plus", "total_points", 10),
    "haul_15": ("prob_15_plus", "total_points", 15),
}


def instant(value):
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.utcoffset() is None:
        raise ValueError("Forecast evidence must include a timezone")
    return result


def player_stats(rows):
    stats = {p["id"]: p["stats"] for p in rows}
    if len(stats) != len(rows):
        raise ValueError("Duplicate player in official results")
    return stats


def score(pairs):
    n = len(pairs)
    if not n:
        return None
    e = 1e-12
    buckets = []
    for i in range(10):
        rows = [(p, y) for p, y in pairs if min(9, int(10 * p)) == i]
        if rows:
            count = len(rows)
            buckets.append({"lower_bound": i / 10, "rows": count,
                            "forecast_mean": fsum(p for p, _ in rows) / count,
                            "observed_rate": fsum(y for _, y in rows) / count})
    return {
        "rows": n,
        "observed_rate": fsum(y for _, y in pairs) / n,
        "probability_mean": fsum(p for p, _ in pairs) / n,
        "brier": fsum((p - y) ** 2 for p, y in pairs) / n,
        "log_loss": -fsum(log(max(e, p if y else 1 - p)) for p, y in pairs) / n,
        "calibration": buckets,
    }


def score_probabilities(rows, observations):
    report = {}
    for metric, (field, statistic, threshold) in METRICS.items():
        predictions = []
        for row in rows:
            probability = row.get(field)
            if probability is None:
                continue
            if type(probability) not in (int, float) or not isfinite(probability) or not 0 <= probability <= 1:
                raise ValueError(f"Invalid archived probability for {metric}")
            outcome = observations[row["player_id"]][statistic]
            if type(outcome) is not int:
                raise ValueError(f"Invalid observed {statistic}")
            predictions.append((probability, outcome >= threshold))
        report[metric] = {"matched_rows_with_probability": len(predictions),
                          "missing_probability": len(rows) - len(predictions),
                          "scores": score(predictions)}
    return report


def score_original(original, official, observations, receipt):
    manifest_file, weekly_file, team_file, pin_file = original
    pins = json.loads(pin_file.read_bytes())
    proof = pins["source_sha256"]
    manifest_raw, weekly_raw, team_raw = (p.read_bytes() for p in (manifest_file, weekly_file, team_file))
    for name, raw in (("manifest", manifest_raw), ("player_gameweek_forecast", weekly_raw), ("team_fdr", team_raw)):
        if sha256(raw).hexdigest() != proof[name]:
            raise ValueError(f"Original archive digest differs from the pinned {name}")
    manifest = json.loads(manifest_raw)
    gw, deadline = receipt["start_gameweek"], instant(receipt["target_deadline"])
    if (manifest["snapshot_id"] != pins["snapshot_id"] or manifest["gameweek"] != gw
            or manifest["season"] != receipt["season"] or instant(manifest["deadline_time"]) != deadline
            or not instant(manifest["forecast_timestamp"]) < deadline
            or manifest["immutable_forecast_package"] is not True or manifest["is_pre_deadline"] is not True):
        raise ValueError("Original forecast identity or deadline differs")
    team = [f for f in json.loads(team_raw) if f["gameweek"] == gw]
    forecast_sides = {f["fixture_id"]: (f["home_team_id"], f["away_team_id"]) for f in team}
    if len(team) != len(forecast_sides) or forecast_sides != {fid: f[:2] for fid, f in official.items()}:
        raise ValueError("Original forecast fixtures differ from settled fixtures")
    rows = json.loads(weekly_raw)
    if (any(row["gameweek"] != gw for row in rows)
            or len({row["player_id"] for row in rows}) != len(rows)
            or any(row["prob_15_plus"] > row["prob_10_plus"] for row in rows)):
        raise ValueError("Invalid original weekly player identities or haul ordering")
    matched = [row for row in rows if row["player_id"] in observations]
    intervals = []
    for row in matched:
        bounds = [row[f"return_p{p}"] for p in (10, 25, 50, 75, 90)]
        if any(type(q) not in (int, float) or not isfinite(q) for q in bounds) or bounds != sorted(bounds):
            raise ValueError("Invalid original score quantiles")
        actual = observations[row["player_id"]]["total_points"]
        intervals.append(bounds[0] <= actual <= bounds[-1])
    return {"snapshot_id": manifest["snapshot_id"], "forecast_at": manifest["forecast_timestamp"],
            "forecast_rows": len(rows), "matched_rows": len(matched), "matched_fixtures": len(official),
            "metrics": score_probabilities(matched, observations),
            "p10_to_p90_observed_coverage": fsum(intervals) / len(intervals) if intervals else None}


def evaluate(forecast_file, receipt_file, archive_file, archive_receipt_file, original=None):
    receipt = json.loads(receipt_file.read_bytes())
    archive_receipt = json.loads(archive_receipt_file.read_bytes())
    raw = gzip.decompress(forecast_file.read_bytes())
    compressed = archive_file.read_bytes()
    if (sha256(raw).hexdigest() != receipt["forecast_sha256"]
            or sha256(compressed).hexdigest() != archive_receipt["sha256"]):
        raise ValueError("Evidence digest does not match its receipt")
    forecast = json.loads(raw)
    archive = json.loads(gzip.decompress(compressed))
    metadata = forecast["metadata"]
    identifying_fields = ("season", "start_gameweek", "calculated_at", "target_deadline")
    if any(receipt[key] != metadata[key] for key in identifying_fields):
        raise ValueError("Forecast receipt metadata differs from its payload")
    gw = receipt["start_gameweek"]
    cutoff = instant(receipt["target_deadline"])
    if not instant(receipt["calculated_at"]) < cutoff < instant(archive["source_snapshot_at"]):
        raise ValueError("Forecast must precede the deadline and the observation must follow it")
    events = {event["id"]: event for event in archive["bootstrap"]["events"]}
    season_year = instant(events[1]["deadline_time"]).year
    event = events[gw]
    if (receipt["season"] != f"{season_year}-{(season_year + 1) % 100:02}"
            or instant(event["deadline_time"]) != cutoff
            or event["finished"] is not True or event["data_checked"] is not True):
        raise ValueError("Target gameweek is unsettled or the deadline differs")
    completed = [f for f in archive["fixtures"] if f["event"] == gw]
    if not completed or any(f["finished"] is not True for f in completed):
        raise ValueError("Target contains missing or unsettled fixtures")
    official = {f["id"]: (f["team_h"], f["team_a"], instant(f["kickoff_time"])) for f in completed}
    predicted = [f for f in forecast["tables"]["team_fixture"] if f["gameweek"] == gw]
    predicted_identities = {
        f["fixture_id"]: (f["home_team_id"], f["away_team_id"], instant(f["kickoff_time"]))
        for f in predicted
    }
    if (len(official) != len(completed) or len(predicted) != len(predicted_identities)
            or official != predicted_identities):
        raise ValueError("Forecast and settled fixture identities differ")
    observations = player_stats(archive["live"][str(gw)]["elements"])
    players = [p for p in forecast["tables"]["player_gameweek"] if p["gameweek"] == gw]
    if len({p["player_id"] for p in players}) != len(players):
        raise ValueError("Duplicate archived player probability")
    matched = [p for p in players if p["player_id"] in observations and p["coverage"] == "complete"]

    result = {"scope": "archived_forecast_diagnostic", "season": receipt["season"],
              "gameweek": gw, "forecast_at": receipt["calculated_at"],
              "deadline": receipt["target_deadline"], "source_run": receipt["run_id"],
              "forecast_rows": len(players), "matched_complete_rows": len(matched),
              "matched_fixtures": len(official), "metrics": score_probabilities(matched, observations)}
    if original:
        result["original"] = score_original(original, official, observations, receipt)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("forecast", "forecast_receipt", "archive", "archive_receipt"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--original", nargs=4, type=Path, metavar=("MANIFEST", "WEEKLY", "TEAM", "PINS"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = json.dumps(evaluate(args.forecast, args.forecast_receipt, args.archive, args.archive_receipt, args.original),
                        indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.write_text(report)
    else:
        print(report, end="")


if __name__ == "__main__":
    main()
