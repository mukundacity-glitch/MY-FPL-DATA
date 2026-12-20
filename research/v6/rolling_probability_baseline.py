"""Research-only walk-forward benchmark of empirical start and return probabilities.

No current roster, status, outcomes at/after the origin or V6 xPts enter fitting.
A fixed warm-up (GW1–9) and holdout (GW10–15) prevent tuning to holdout results.
Only complete single-fixture rounds are admitted. This is not production math.
"""
import argparse
from collections import Counter, defaultdict
from math import fsum, isfinite, log
from pathlib import Path
import gzip
import hashlib
import json

CUTOFF = 15
HOLDOUT = 10
PRIOR = 6.0
HALF_LIFE = 4.0
TARGETS = {"start": lambda s: s["starts"] >= 1,
           "haul_10": lambda s: s["total_points"] >= 10,
           "haul_15": lambda s: s["total_points"] >= 15}


def load_rounds(raw, expected_sha256):
    if hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("Archive digest mismatch")
    archive = json.loads(gzip.decompress(raw))
    events = {e["id"]: e for e in archive["bootstrap"]["events"]}
    rounds = {}
    for gw in range(1, CUTOFF + 1):
        event = events[gw]
        fixtures = [f for f in archive["fixtures"] if f["event"] == gw]
        clubs = [f[k] for f in fixtures for k in ("team_h", "team_a")]
        if (event["finished"] is not True or event["data_checked"] is not True
                or len(fixtures) != 10 or len(set(clubs)) != 20
                or any(f["finished"] is not True for f in fixtures)):
            raise ValueError(f"Round {gw} is not a settled single-fixture slate")
        rows = {}
        for p in archive["live"][str(gw)]["elements"]:
            pid, s = p["id"], p["stats"]
            if (pid in rows or type(pid) is not int or pid <= 0
                    or type(s["starts"]) is not int or s["starts"] not in (0, 1)
                    or type(s["minutes"]) is not int or not 0 <= s["minutes"] <= 90
                    or type(s["total_points"]) is not int):
                raise ValueError(f"Invalid outcome in GW{gw}")
            rows[pid] = s
        if not rows:
            raise ValueError(f"Empty GW{gw}")
        rounds[gw] = rows
    return rounds


def distribution(history, prior, target_gw):
    if not history or not prior:
        raise ValueError("Missing past evidence")
    if any(w >= target_gw for w, _ in history + prior):
        raise ValueError("Future outcome in fitting")
    pool = Counter(s["total_points"] for _, s in prior)
    total = sum(pool.values())
    pmf = {v: PRIOR * n / total for v, n in pool.items()}
    base_start = fsum(s["starts"] for _, s in prior) / len(prior)
    start_num, denom = PRIOR * base_start, PRIOR
    for w, s in history:
        weight = 2 ** (-(target_gw - 1 - w) / HALF_LIFE)
        denom += weight
        start_num += weight * s["starts"]
        v = s["total_points"]
        pmf[v] = pmf.get(v, 0.0) + weight
    return start_num / denom, {v: n / denom for v, n in pmf.items()}


def pooled(prior):
    counts = Counter(s["total_points"] for _, s in prior)
    return fsum(s["starts"] for _, s in prior) / len(prior), {v: n / len(prior) for v, n in counts.items()}


def score_dist(pmf, actual):
    if not pmf or any(not isfinite(p) or p < 0 for p in pmf.values()) or abs(fsum(pmf.values()) - 1) > 1e-10:
        raise ValueError("Invalid score distribution")
    # Discrete CRPS via CDF at every integer, including the outcome support.
    lo, hi = min(min(pmf), actual), max(max(pmf), actual)
    cdf, crps = 0.0, 0.0
    for v in range(lo, hi):
        cdf += pmf.get(v, 0.0)
        crps += (cdf - float(actual <= v)) ** 2
    def quantile(q):
        c = 0.0
        for v in sorted(pmf):
            c += pmf[v]
            if c >= q:
                return v
        return max(pmf)
    return crps, quantile(.1) <= actual <= quantile(.9)


def score_binary(pairs):
    return {"rows": len(pairs), "observed_rate": fsum(y for _, y in pairs) / len(pairs),
            "forecast_mean": fsum(p for p, _ in pairs) / len(pairs),
            "brier": fsum((p-y)**2 for p,y in pairs)/len(pairs),
            "log_loss": -fsum(log(max(1e-12, p if y else 1-p)) for p,y in pairs)/len(pairs)}


def evaluate(rounds):
    hist = defaultdict(list)
    all_scores = defaultdict(list)
    fold_rows = []
    for gw in range(1, CUTOFF+1):
        observations = rounds[gw]
        # Only players who have appeared before the prediction origin.
        # No selection using target outcome, minutes, or post-origin roster.
        eligible = {pid for pid, h in hist.items() if any(s["minutes"] > 0 for _,s in h)}
        if gw >= HOLDOUT:
            prior = [(w,s) for pid in sorted(eligible) for w,s in hist[pid]]
            base_start, base_pmf = pooled(prior)
            fold = defaultdict(list)
            matched = eligible & observations.keys()
            for pid in sorted(matched):
                actual = observations[pid]
                start, pmf = distribution(hist[pid], prior, gw)
                for label, (p_start, p_dist) in (("pooled", (base_start,base_pmf)), ("shrunk_recent", (start,pmf))):
                    for metric, truth in TARGETS.items():
                        p = p_start if metric == "start" else fsum(v for k,v in p_dist.items() if k >= int(metric[-2:]))
                        fold[(label,metric)].append((p, truth(actual)))
                    fold[(label,"distribution")].append(score_dist(p_dist, actual["total_points"]))
            fold_rows.append({"gameweek":gw,"eligible":len(eligible),"matched":len(matched),
                              "metrics": summarize(fold)})
            for k,v in fold.items(): all_scores[k].extend(v)
        for pid, s in observations.items():
            hist[pid].append((gw,s))
    return {"scope":"retrospective_component_research_only","warmup_gameweeks":[1,9],
            "holdout_gameweeks":[10,15],"fixed_prior_weight":PRIOR,"half_life":HALF_LIFE,
            "folds":fold_rows,"aggregate":summarize(all_scores)}


def summarize(scores):
    out = defaultdict(dict)
    for (label,metric),values in scores.items():
        if metric == "distribution":
            out[label][metric] = {"rows":len(values),"crps":fsum(v for v,_ in values)/len(values),
                                 "p10_p90_coverage":fsum(y for _,y in values)/len(values)}
        else:
            out[label][metric] = score_binary(values)
    return dict(out)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--sha256",required=True)
    args=parser.parse_args()
    report=evaluate(load_rounds(args.archive.read_bytes(),args.sha256))
    report["archive_sha256"]=args.sha256
    print(json.dumps(report,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
