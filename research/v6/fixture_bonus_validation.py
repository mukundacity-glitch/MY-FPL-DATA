"""Reconcile official fixture bonus and replay the historical BPS research candidate."""
import argparse
from collections import Counter, defaultdict
import gzip
import json
from math import fsum
from pathlib import Path

from rolling_probability_baseline import load_rounds, score_binary
from start_probability_validation import prior_rounds_at_origin
from vortex_math import metrics

REVIEW = range(10, 16)


def _observations(archive):
    fixtures = defaultdict(list)
    validation = Counter()
    for f in archive["fixtures"]:
        gw = f["event"]
        if gw not in range(1, 16):
            continue
        stats = {record["identifier"]: record for record in f["stats"]}
        scores, clubs, bonus = {}, {}, {}
        for side, team in (("h", f["team_h"]), ("a", f["team_a"])):
            for row in stats["bps"][side]:
                pid, score = row["element"], row["value"]
                if pid in scores:
                    raise ValueError("Duplicate official BPS row")
                scores[pid], clubs[pid] = score, team
            for row in stats["bonus"][side]:
                pid, points = row["element"], row["value"]
                if pid in bonus or clubs.get(pid) != team or type(points) is not int or points not in (1, 2, 3):
                    raise ValueError("Invalid official fixture bonus award")
                bonus[pid] = points
        actual = {k: v for k, v in metrics.allocate_fixture_bonus(scores).items() if v}
        if actual != bonus:
            raise ValueError(f"Official bonus mismatch in fixture {f['id']}")
        ranked = sorted(scores.values(), reverse=True)
        tie = any(ranked[i] == ranked[i + 1] for i in range(min(3, len(ranked) - 1)))
        validation.update(fixtures=1, bps_rows=len(scores), awarding_ties=int(tie),
                          winners=len(bonus), negative_bps=sum(v < 0 for v in scores.values()))
        fixtures[gw].append((f, scores, clubs, bonus))
    return fixtures, dict(validation)


def _predictions(fixtures, past, f, gw):
    dated = defaultdict(list)
    latest_club = {}
    earlier_bonus = defaultdict(list)
    minutes_window = set(past[-6:])
    for prior in past:
        for _, scores, clubs, bonus in fixtures[prior]:
            for pid, bps in scores.items():
                dated[pid].append((prior, bps))
                earlier_bonus[pid].append(bonus.get(pid, 0))
                latest_club[pid] = clubs[pid]
    teams = {f[k]: [] for k in ("team_h", "team_a")}
    weights, logs, baseline = {}, {}, {}
    prior_rate = 3 / 30
    for pid, club in sorted(latest_club.items()):
        if club not in teams or dated[pid][-1][0] not in minutes_window:
            continue
        num = sum(w in minutes_window for w, _ in dated[pid])
        denom = sum(w >= dated[pid][0][0] for w in minutes_window)
        p = (num + 2 * 0.65) / (denom + 2)
        weights[pid], logs[pid] = p, dated[pid]
        teams[club].append(pid)
        bonuses = earlier_bonus[pid]
        baseline[pid] = ((sum(v > 0 for v in bonuses) + 3 * prior_rate) / (len(bonuses)+3) * p,
                         sum(bonuses) / len(bonuses) * p,
                         fsum(score for _, score in dated[pid]) / len(dated[pid]) * p, club)
    if any(len(pids) < 11 for pids in teams.values()):
        return None, baseline
    outcome = metrics.candidate_fixture_bonus(teams, weights, logs, fixture_id=f["id"], target_gameweek=gw)
    return outcome, baseline


def _player_minutes(archive, gw, fixture):
    return {
        p["id"]: sum(s["value"] for row in p["explain"] if row["fixture"] == fixture
                      for s in row["stats"] if s["identifier"] == "minutes")
        for p in archive["live"][str(gw)]["elements"]
    }


def evaluate(raw, digest):
    load_rounds(raw, digest)
    archive = json.loads(gzip.decompress(raw))
    fixtures, rules = _observations(archive)
    bonus_rows = defaultdict(list)
    bps_error = defaultdict(list)
    bonus_error = defaultdict(list)
    coverage = Counter()
    folds = []
    for gw in REVIEW:
        past = prior_rounds_at_origin(archive, gw)
        fold = Counter()
        for f, bps, clubs, bonus in fixtures[gw]:
            predicted, baseline = _predictions(fixtures, past, f, gw)
            minutes = _player_minutes(archive, gw, f["id"])
            fold.update(fixtures=1, scored_fixtures=int(predicted is not None),
                        official_winners=len(bonus), played_without_bps=sum(
                            m > 0 and pid not in bps for pid, m in minutes.items()
                        ))
            if predicted is None:
                continue
            fold["winners_in_cohort"] += len(set(bonus) & predicted.keys())
            fold["forecast_rows"] += len(predicted)
            for pid, row in predicted.items():
                # Outcome scoring uses the known official bonus table even when
                # the forecast cohort missed a real participant. Coverage is separate.
                y = bonus.get(pid, 0)
                prob = fsum(row["bonus_probabilities"][1:])
                old_prob, old_mean, bps_baseline, predicted_club = baseline[pid]
                bonus_rows["candidate"].append((prob, y > 0))
                bonus_rows["historical_rate"].append((old_prob, y > 0))
                bonus_error["candidate"].append(abs(row["expected_bonus"] - y))
                bonus_error["historical_rate"].append(abs(old_mean - y))
                if pid in bps:
                    fold["scored_players_on_different_club"] += int(clubs[pid] != predicted_club)
                    actual_bps = bps[pid]
                elif minutes.get(pid) == 0:
                    actual_bps = 0
                else:
                    continue
                bps_error["candidate"].append(abs(row["expected_bps"] - actual_bps))
                bps_error["historical_rate"].append(abs(bps_baseline - actual_bps))
        folds.append({"gameweek": gw, "prior_gameweeks": past, **fold})
        coverage.update(fold)
    return {
        "scope": "retrospective_research_only",
        "archive_sha256": digest,
        "observed_allocation": rules,
        "review_gameweeks": list(REVIEW),
        "forecast_cohort": "recent previously scored players on last observed clubs; BPS recorded appearance proxy",
        "coverage": dict(coverage),
        "bonus": {m: {**score_binary(v), "bonus_points_mae": fsum(bonus_error[m]) / len(v)}
                  for m, v in bonus_rows.items()},
        "bps": {m: {"matched_rows": len(values), "mae": fsum(values) / len(values)}
                for m, values in bps_error.items()},
        "review_folds": folds,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.archive.read_bytes(), args.sha256), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
