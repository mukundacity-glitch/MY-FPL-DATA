"""Retrospective distribution and pairwise covariance diagnostics through GW15."""
import argparse
from collections import defaultdict
import gzip
import json
from math import fsum, log
from pathlib import Path

from rolling_probability_baseline import load_rounds, score_dist
from start_probability_validation import prior_rounds_at_origin
from vortex_math import metrics
from vortex_math._core.points_risk import _historical_weights

FIRST_ORIGIN = 4
REVIEW_START = 10
REVIEW_END = 15


def _pmf_scores(pmf, outcome):
    return *score_dist(pmf, outcome), -log(max(1e-12, pmf.get(outcome, 0.0)))


def _distribution_summary(rows):
    return {
        "rows": len(rows),
        "crps": fsum(r[0] for r in rows) / len(rows),
        "p10_p90_coverage": fsum(r[1] for r in rows) / len(rows),
        "log_loss": fsum(r[2] for r in rows) / len(rows),
    }


def _previous_fixture_pairs(archive, gw):
    """Choose deterministic disjoint pairs using earlier shared fixture evidence."""
    valid = {f["id"] for f in archive["fixtures"] if f["event"] == gw and f["finished"] is True}
    fixtures = defaultdict(list)
    for row in archive["live"][str(gw)]["elements"]:
        matches = [f["fixture"] for f in row["explain"] if f["fixture"] in valid]
        if row["stats"]["minutes"] > 0 and len(matches) == 1:
            fixtures[matches[0]].append(row["id"])
    for players in fixtures.values():
        ordered = sorted(players)
        yield from zip(ordered[::2], ordered[1::2])


def _pair_summary(rows):
    if not rows:
        raise ValueError("No matched covariance review pairs")
    return {
        "pairs": len(rows),
        "candidate_mse": fsum((predicted - realized) ** 2 for predicted, realized in rows) / len(rows),
        "zero_covariance_mse": fsum(realized ** 2 for _, realized in rows) / len(rows),
        "mean_predicted_covariance": fsum(predicted for predicted, _ in rows) / len(rows),
        "mean_residual_product": fsum(realized for _, realized in rows) / len(rows),
    }


def evaluate(raw, digest):
    rounds = load_rounds(raw, digest)
    archive = json.loads(gzip.decompress(raw))
    residual_by_gw = {}
    distribution_folds = []
    covariance_folds = []
    aggregate = defaultdict(list)
    aggregate_pairs = []

    for gw in range(FIRST_ORIGIN, REVIEW_END + 1):
        past = prior_rounds_at_origin(archive, gw)
        histories = defaultdict(list)
        for week in past:
            for pid, stats in rounds[week].items():
                histories[pid].append((week, stats))
        cohort = {pid: rows for pid, rows in histories.items() if any(s["minutes"] > 0 for _, s in rows)}
        forecast = metrics.candidate_points_distributions(cohort, gw, single_fixture_round=True)
        matched = sorted(cohort.keys() & rounds[gw].keys())
        residual = {
            pid: rounds[gw][pid]["total_points"] - forecast[pid]["expected_points"]
            for pid in matched
        }
        if gw >= REVIEW_START:
            bands = defaultdict(list)
            previous = _historical_weights(cohort, gw)
            for pid in matched:
                pmf = previous[pid]
                total = fsum(pmf.values())
                outcome = rounds[gw][pid]["total_points"]
                bands["empirical"].append(_pmf_scores({k: p / total for k, p in pmf.items()}, outcome))
                bands["candidate"].append(_pmf_scores(forecast[pid]["pmf"], outcome))
            for name, rows in bands.items():
                aggregate[name].extend(rows)
            distribution_folds.append({
                "gameweek": gw, "prior_gameweeks": past, "cohort": len(cohort),
                "matched": len(matched), "official_rows": len(rounds[gw]),
                **{name: _distribution_summary(rows) for name, rows in bands.items()},
            })

            covariance_rows = []
            excluded = 0
            for a, b in _previous_fixture_pairs(archive, past[-1]):
                if a not in residual or b not in residual:
                    excluded += 1
                    continue
                aligned = [
                    (w, {a: residual_by_gw[w][a], b: residual_by_gw[w][b]})
                    for w in past
                    if w in residual_by_gw and a in residual_by_gw[w] and b in residual_by_gw[w]
                ]
                try:
                    matrix = metrics.candidate_points_covariance(
                        {a: forecast[a]["pmf"], b: forecast[b]["pmf"]}, aligned, target_gameweek=gw
                    )
                except ValueError:
                    excluded += 1
                    continue
                covariance_rows.append((matrix["covariance"][0][1], residual[a] * residual[b]))
            if covariance_rows:
                aggregate_pairs.extend(covariance_rows)
                covariance_folds.append({
                    "gameweek": gw, "excluded": excluded, **_pair_summary(covariance_rows)
                })
        residual_by_gw[gw] = residual

    return {
        "scope": "retrospective_research_only",
        "archive_sha256": digest,
        "review_gameweeks": [REVIEW_START, REVIEW_END],
        "distribution": {**{k: _distribution_summary(v) for k, v in aggregate.items()},
                         "folds": distribution_folds},
        "covariance": {
            "selection": "disjoint player pairs sharing a fixture in the last eligible earlier gameweek",
            "target": "next-round residual product; future fixture identity and team structure not certified",
            "benchmark": _pair_summary(aggregate_pairs),
            "folds": covariance_folds,
        },
        "activation": "requires independent prospective evidence and complete fixture attribution",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.archive.read_bytes(), args.sha256), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
