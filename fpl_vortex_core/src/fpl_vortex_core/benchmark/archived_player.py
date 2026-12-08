"""Reproduce a research-only comparison of archived prospective player forecasts.

Compare against contemporaneous official epNext on identical player/GW rows.
Never fill null predictions, pool model revisions as one candidate, or promote.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
from statistics import mean

from ..ingestion.point_in_time import instant


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def index(rows, key):
    result = {}
    for row in rows:
        value = row[key]
        if type(value) is not int or value <= 0 or value in result:
            raise ValueError(f"Invalid or duplicate {key}: {value}")
        result[value] = row
    return result


def verified_blob(root, item):
    path = (root / item["destination"]).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError("Archive path escaped root")
    raw = path.read_bytes()
    header = f"blob {len(raw)}\0".encode()
    if hashlib.sha1(header + raw).hexdigest() != item["git_blob_sha"]:
        raise ValueError("Archived blob identity mismatch")
    return json.loads(gzip.decompress(raw))


def compare_pair(forecast, outcome):
    if forecast["schemaVersion"] != 1 or outcome["schemaVersion"] != 1:
        raise ValueError("Unsupported archive schema")
    if forecast["source"] != "prospective-only" or outcome["source"] != "official-fpl-event-live":
        raise ValueError("Unsupported evidence origin")
    for field in ("inputId", "season", "targetGw", "modelVersion"):
        if forecast[field] != outcome[field]:
            raise ValueError(f"Forecast/outcome identity mismatch: {field}")
    gw = forecast["targetGw"]
    deadline = instant(forecast["deadlineAt"])
    if not instant(forecast["retrievedAt"]) <= instant(forecast["computedAt"]) < deadline < instant(outcome["observedAt"]):
        raise ValueError("Forecast/outcome chronology invalid")
    snapshot = forecast["snapshot"]
    event = index(snapshot["gameweeks"], "id")[gw]
    if instant(event["deadlineTime"]) != deadline or event["finished"] or event["dataChecked"]:
        raise ValueError("Target event is not a pre-deadline observation")
    if snapshot["meta"]["stale"] is not False or snapshot["meta"]["upstreamOk"] is not True:
        raise ValueError("Unhealthy archived snapshot")
    players = index(snapshot["players"], "id")
    predictions = index(forecast["predictions"], "playerId")
    actuals = index(outcome["outcomes"], "playerId")
    if set(predictions) != set(players):
        raise ValueError("Forecast player roster mismatch")
    pairs = []
    minutes_errors = []
    missing_prediction = unmatched_outcome = missing_baseline = 0
    by_position = {}
    for pid, row in predictions.items():
        picks = index(row["gameweeks"], "gw")
        q = picks.get(gw)
        actual = actuals.get(pid)
        if q is None or not number(q.get("points")):
            missing_prediction += 1
            continue
        if actual is None or not number(actual.get("points")):
            unmatched_outcome += 1
            continue
        if number(q.get("expectedMinutes")) and number(actual.get("minutes")):
            minutes_errors.append(abs(q["expectedMinutes"] - actual["minutes"]))
        baseline = players[pid].get("epNext")
        if not number(baseline):
            missing_baseline += 1
            continue
        pair = (q["points"] - actual["points"], baseline - actual["points"])
        pairs.append(pair)
        by_position.setdefault(str(players[pid].get("position", "unknown")), []).append(pair)
    def metrics(rows):
        if not rows:
            return {"matched": 0, "model_mae": None, "official_mae": None,
                    "model_rmse": None, "official_rmse": None}
        return {"matched": len(rows), "model_mae": mean(abs(a) for a, _ in rows),
                "official_mae": mean(abs(b) for _, b in rows),
                "model_rmse": math.sqrt(mean(a*a for a, _ in rows)),
                "official_rmse": math.sqrt(mean(b*b for _, b in rows))}
    return {"gameweek": gw, "season": forecast["season"], "model_version": forecast["modelVersion"],
            "computed_at": forecast["computedAt"], "deadline_at": forecast["deadlineAt"],
            "outcome_observed_at": outcome["observedAt"], "prediction_rows": len(predictions),
            "outcome_rows": len(actuals), "missing_prediction": missing_prediction,
            "unmatched_outcome": unmatched_outcome, "missing_baseline": missing_baseline,
            "outcome_without_prediction_row": len(set(actuals) - set(predictions)),
            "minutes_matched": len(minutes_errors),
            "minutes_mae": mean(minutes_errors) if minutes_errors else None,
            "positions": {k: metrics(v) for k, v in sorted(by_position.items())}, **metrics(pairs)}


def evaluate(root, manifest):
    files = manifest["files"]
    if len({x["destination"] for x in files}) != len(files):
        raise ValueError("Duplicate archived path")
    items = {x["destination"]: x for x in files}
    results = []
    for path, item in sorted(items.items()):
        if path.endswith(".outcome.json.gz"):
            continue
        if not path.endswith(".json.gz"):
            raise ValueError("Invalid archive extension")
        outcome_path = path.removesuffix(".json.gz") + ".outcome.json.gz"
        results.append(compare_pair(verified_blob(root, item), verified_blob(root, items[outcome_path])))
    if len(results) != manifest["selected_pairs"] or len(files) != 2 * len(results):
        raise ValueError("Archive pair coverage mismatch")
    if len({(x["season"], x["gameweek"]) for x in results}) != len(results):
        raise ValueError("Repeated gameweek would overweight evidence")
    summaries = {}
    for model in sorted({x["model_version"] for x in results}):
        rows = [x for x in results if x["model_version"] == model]
        n = sum(x["matched"] for x in rows)
        total = sum(x["prediction_rows"] for x in rows)
        summaries[model] = {
            "gameweeks": len(rows), "matched": n, "prediction_rows": total,
            "coverage": n / total if total else 0,
            "model_mae": sum(x["matched"] * x["model_mae"] for x in rows if x["matched"]) / n if n else None,
            "official_mae": sum(x["matched"] * x["official_mae"] for x in rows if x["matched"]) / n if n else None,
            "model_rmse": math.sqrt(sum(x["matched"] * x["model_rmse"]**2 for x in rows if x["matched"]) / n) if n else None,
            "official_rmse": math.sqrt(sum(x["matched"] * x["official_rmse"]**2 for x in rows if x["matched"]) / n) if n else None,
        }
    return {"status": "research_only", "promotion_allowed": False, "gameweeks": results,
            "by_model_version": summaries,
            "limitations": ["Archived comparison, not executable legacy-model walk-forward.",
                            "Selected sample; not all archived pairs.",
                            "Incomplete coverage and insufficient independent gameweeks.",
                            "No team or decision-model promotion evidence."]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    manifest = json.loads((args.root / "historical_evidence/website_forecasts/source_manifest.json").read_text())
    print(json.dumps(evaluate(args.root, manifest), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
