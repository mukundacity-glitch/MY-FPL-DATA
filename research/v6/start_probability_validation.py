"""Replay the standalone start candidate against the existing start baselines."""
import argparse
from collections import defaultdict
from datetime import datetime, timedelta
import gzip
from hashlib import sha256
from itertools import product
import json
from math import fsum
from pathlib import Path
from random import Random

from rolling_probability_baseline import load_rounds, score_binary
from vortex_math._core.start_probability import candidate_start_probability

SELECTION = (4, 9)
REVIEW = (10, 15)
BASELINE = (6.0, 4.0)  # prior weight and half-life of the existing research baseline
GRID = (*product((0.5, 1.0, 2.0, 4.0), (1.5, 3.0, 6.0)), BASELINE)
SETTLEMENT_BUFFER = timedelta(hours=6)


def _utc(value):
    dt = datetime.fromisoformat(value)
    if dt.utcoffset() is None:
        raise ValueError("Unzoned timestamp")
    return dt


def prior_rounds_at_origin(archive, target):
    """Check the entire prior slate against a conservative kickoff buffer."""
    deadlines = {e["id"]: _utc(e["deadline_time"]) for e in archive["bootstrap"]["events"]}
    finish_bound = {}
    for fixture in archive["fixtures"]:
        gw = fixture["event"]
        if gw in range(1, target):
            bound = _utc(fixture["kickoff_time"]) + SETTLEMENT_BUFFER
            finish_bound[gw] = max(finish_bound.get(gw, bound), bound)
    origins = [gw for gw, bound in sorted(finish_bound.items()) if bound <= deadlines[target]]
    return origins


def calibration(pairs):
    buckets = [[] for _ in range(10)]
    for p, y in pairs:
        buckets[min(9, int(p * 10))].append((p, y))
    bins = [
        {"lower": i / 10, "rows": len(rows),
         "mean_probability": fsum(p for p, _ in rows) / len(rows),
         "observed_rate": fsum(y for _, y in rows) / len(rows)}
        for i, rows in enumerate(buckets) if rows
    ]
    return {
        "ece_equal_width_10": fsum(
            b["rows"] * abs(b["observed_rate"] - b["mean_probability"]) for b in bins
        ) / len(pairs),
        "bins": bins,
    }


def evaluate(raw, digest):
    rounds = load_rounds(raw, digest)
    archive = json.loads(gzip.decompress(raw))
    forecasts = {}
    coverage = {}
    for target in range(SELECTION[0], REVIEW[1] + 1):
        past = prior_rounds_at_origin(archive, target)
        history = defaultdict(list)
        appeared = set()
        for gw in past:
            for pid, player in rounds[gw].items():
                history[pid].append((gw, player["starts"] == 1))
                if player["minutes"] > 0:
                    appeared.add(pid)
        if not appeared:
            raise ValueError("No prior appeared players")
        prior = fsum(s for pid in appeared for _, s in history[pid]) / sum(
            len(history[pid]) for pid in appeared
        )
        eligible = sorted(appeared & rounds[target].keys())
        truth = [rounds[target][pid]["starts"] == 1 for pid in eligible]
        scores = {"pooled": list(zip([prior] * len(eligible), truth, strict=True))}
        for weight, half_life in GRID:
            predicted = [
                candidate_start_probability(
                    history[pid], target_gameweek=target, prior_probability=prior,
                    prior_weight=weight, half_life=half_life
                )
                for pid in eligible
            ]
            scores[(weight, half_life)] = list(zip(predicted, truth, strict=True))
        forecasts[target] = scores
        coverage[target] = {
            "prior_rounds": past, "previously_appeared": len(appeared), "matched": len(eligible),
            "official_rows": len(rounds[target]),
        }

    def rows(model, span):
        return [pair for gw in range(span[0], span[1] + 1) for pair in forecasts[gw][model]]

    train = {g: score_binary(rows(g, SELECTION)) for g in GRID}
    qualifies = [
        g for g in GRID if train[g]["brier"] < train[BASELINE]["brier"]
        and train[g]["log_loss"] < train[BASELINE]["log_loss"]
    ]
    chosen = min(qualifies, key=lambda g: (train[g]["log_loss"], train[g]["brier"], g), default=BASELINE)
    models = {"pooled": "pooled", "previous_shrunk_recent": BASELINE, "selected": chosen}
    folds = {
        str(gw): {**coverage[gw], **{label: score_binary(forecasts[gw][g])
                                    for label, g in models.items()}}
        for gw in range(REVIEW[0], REVIEW[1] + 1)
    }
    review = {
        label: {**score_binary(rows(g, REVIEW)), **calibration(rows(g, REVIEW))}
        for label, g in models.items()
    }
    blocks = [
        [((a - y) ** 2 - (b - y) ** 2) for (a, y), (b, _) in
         zip(forecasts[gw][chosen], forecasts[gw][BASELINE], strict=True)]
        for gw in range(REVIEW[0], REVIEW[1] + 1)
    ]
    rng = Random(20261220)
    samples = []
    for _ in range(5000):
        picks = rng.choices(blocks, k=len(blocks))
        samples.append(fsum(v for block in picks for v in block) / sum(map(len, picks)))
    samples.sort()
    return {
        "scope": "retrospective_research_only", "archive_sha256": digest,
        "target": "starts at least once in a verified single-fixture gameweek",
        "prior_cutoff": "each admitted fixture kickoff plus six hours before target deadline",
        "selection_gameweeks": SELECTION, "review_gameweeks": REVIEW,
        "baseline": BASELINE, "selected_prior_weight_half_life": chosen,
        "selection_scores": {f"prior={g[0]},half_life={g[1]}": v for g, v in train.items()},
        "review": review, "review_folds": folds,
        "paired_brier_difference_block_bootstrap": {
            "lower_2_5": samples[125], "upper_97_5": samples[4874],
            "blocks": len(blocks), "replicates": 5000, "illustrative_only": True,
        },
        "release": "research_only",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    raw = args.archive.read_bytes()
    if sha256(raw).hexdigest() != args.sha256:
        raise ValueError("Archive digest mismatch")
    print(json.dumps(evaluate(raw, args.sha256), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
