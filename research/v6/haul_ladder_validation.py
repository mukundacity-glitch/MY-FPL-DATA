"""Compare coherent 10+ and 15+ haul estimates across past forecast origins."""
import argparse
from collections import defaultdict
import gzip
import json
from math import fsum, log
from pathlib import Path

from rolling_probability_baseline import load_rounds, score_binary
from start_probability_validation import prior_rounds_at_origin
from vortex_math import metrics
from vortex_math._core.haul_ladder import SELECTED_MODEL_SHARE, _components, _ladder

SHARES = (0.0, 0.25, 0.5, 0.75, 1.0)
INCUMBENT = "previous_capped_15"
EMPIRICAL = "shrunk_recent"
EPS = 1e-12
SELECTION = range(4, 10)
REVIEW = range(10, 16)


def ladder_scores(rows):
    if not rows or any(not 0 <= p15 <= p10 <= 1 for p10, p15, _ in rows):
        raise ValueError("Invalid probability ladder")
    scores = {}
    for cutoff, idx in ((10, 0), (15, 1)):
        binary = [(row[idx], row[2] >= cutoff) for row in rows]
        scores[str(cutoff)] = {**score_binary(binary), "events": sum(y for _, y in binary)}
    def actual_class_probability(p10, p15, points):
        if points >= 15:
            return p15
        return p10 - p15 if points >= 10 else 1 - p10
    scores["joint_log_loss"] = -fsum(
        log(max(EPS, actual_class_probability(a, b, y))) for a, b, y in rows
    ) / len(rows)
    scores["zero_probability_actual_class"] = sum(
        actual_class_probability(a, b, y) == 0 for a, b, y in rows
    )
    return scores


def model_name(share):
    return INCUMBENT if share == 0 else f"opportunity_share_{share}"


def evaluate(raw, digest):
    rounds = load_rounds(raw, digest)
    archive = json.loads(gzip.decompress(raw))
    folds = {}
    details = {}
    for gw in (*SELECTION, *REVIEW):
        history = defaultdict(list)
        past = prior_rounds_at_origin(archive, gw)
        for p in past:
            for pid, row in rounds[p].items():
                history[pid].append((p, row))
        cohort = {
            pid: history[pid]
            for pid in sorted(history)
            if any(row["minutes"] > 0 for _, row in history[pid])
        }
        inputs = _components(cohort, gw, True)
        _, empirical, _ = inputs
        choices = {model_name(s): _ladder(*inputs, s) for s in SHARES}
        choices[EMPIRICAL] = empirical[10], empirical[15]
        p10, p15 = choices[model_name(SELECTED_MODEL_SHARE)]
        public = metrics.candidate_haul_probabilities(cohort, gw, single_fixture_round=True)
        if any(public[pid] != {"haul_10_probability": p10[pid], "haul_15_probability": p15[pid]} for pid in public):
            raise ValueError("Public API disagrees with review candidate")
        baseline_p15 = metrics.candidate_haul15(cohort, empirical[10], gw, single_fixture_round=True)
        if baseline_p15 != choices[INCUMBENT][1]:
            raise ValueError("Incumbent reference disagrees with existing API")
        matched = sorted(cohort.keys() & rounds[gw].keys())
        folds[gw] = {
            name: [(h10[pid], h15[pid], rounds[gw][pid]["total_points"]) for pid in matched]
            for name, (h10, h15) in choices.items()
        }
        ref = choices[INCUMBENT][1]
        details[gw] = {
            "prior_gameweeks": past, "eligible": len(cohort), "matched": len(matched),
            "official_rows": len(rounds[gw]),
            "max_change_to_previous_p15": max(abs(p15[pid] - ref[pid]) for pid in cohort),
        }

    def aggregate(window, models):
        return {
            name: ladder_scores([row for gw in window for row in folds[gw][name]])
            for name in models
        }

    train = aggregate(SELECTION, (*map(model_name, SHARES), EMPIRICAL))
    base = train[INCUMBENT]
    admissible = [
        name for name, score in train.items()
        if name not in (INCUMBENT, EMPIRICAL)
        and all(score["10"][metric] < base["10"][metric] for metric in ("brier", "log_loss"))
        and all(score["15"][metric] <= base["15"][metric] for metric in ("brier", "log_loss"))
    ]
    selected = min(admissible, key=lambda name: (train[name]["joint_log_loss"], name), default=INCUMBENT)
    if selected != model_name(SELECTED_MODEL_SHARE):
        raise ValueError("Selected hyperparameter differs from the pinned release candidate")
    retained = (EMPIRICAL, INCUMBENT, selected)
    return {
        "scope": "retrospective_research_only", "archive_sha256": digest,
        "selection_gameweeks": list(SELECTION), "review_gameweeks": list(REVIEW),
        "selection_rule": "improve 10+ Brier and log loss, preserve 15+ Brier and log loss, minimize joint log loss",
        "selected": selected, "selection": train, "review": aggregate(REVIEW, retained),
        "review_folds": [
            {"gameweek": gw, **details[gw],
             "scores": {name: ladder_scores(folds[gw][name]) for name in retained}}
            for gw in REVIEW
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.archive.read_bytes(), args.sha256), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
