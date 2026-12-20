"""Rare-tail research benchmark; no runtime activation or production forecast change.

Fixed candidate family: opportunity exposure, opportunity xGI, opportunity Poisson
tail. Select on GW4–9 only; disclose GW10–15 as exploratory re-use, not external
holdout. Use only past individual observations, no current roster, status, or
future fixture outcomes. The prior archive can include retrospective corrections.
"""
import argparse
from collections import defaultdict
from math import exp, fsum, isfinite, log
from pathlib import Path
import json
import random
from rolling_probability_baseline import load_rounds, distribution, pooled, score_binary
from vortex_math._core.haul_tail import opportunity_components, capped_normalize, candidate_haul15, EPS

CANDIDATES = ("exposure", "attack_linear", "attack_poisson")
MODES = ("pooled", "shrunk_recent", *CANDIDATES)
TRAIN = range(4, 10)
REVIEW = range(10, 16)


def poisson_2plus(rate):
    if not isfinite(rate) or rate < 0:
        raise ValueError("Invalid Poisson rate")
    return max(0.0, 1.0 - exp(-rate)*(1.0+rate))


def risk_scores(history, prior, gw):
    exposure, rate, pool_xgi90 = opportunity_components(history,prior,gw)
    linear = .25+.75*rate/max(pool_xgi90,EPS)
    tail = .25+.75*poisson_2plus(rate)/max(poisson_2plus(pool_xgi90),EPS)
    return {"exposure":exposure,"attack_linear":exposure*linear,"attack_poisson":exposure*tail}


def forecast(hist, gw):
    eligible = sorted(pid for pid,h in hist.items() if any(s["minutes"]>0 for _,s in h))
    prior = [(w,s) for pid in eligible for w,s in hist[pid]]
    if not prior or any(w>=gw for w,_ in prior):
        raise ValueError("Invalid chronological evidence")
    _, pool_pmf = pooled(prior)
    base = fsum(p for v,p in pool_pmf.items() if v>=15)
    preds = {mode:{} for mode in MODES}
    caps={}; risk={mode:{} for mode in CANDIDATES}
    for pid in eligible:
        _, pmf=distribution(hist[pid],prior,gw)
        caps[pid]=fsum(p for v,p in pmf.items() if v>=10)
        preds["pooled"][pid]=base
        preds["shrunk_recent"][pid]=fsum(p for v,p in pmf.items() if v>=15)
        for mode,value in risk_scores(hist[pid],prior,gw).items():
            risk[mode][pid]=value
    for mode in ("exposure","attack_poisson"):
        preds[mode]=capped_normalize(risk[mode],caps,base)
    preds["attack_linear"]=candidate_haul15({pid:hist[pid] for pid in eligible},caps,gw,single_fixture_round=True)
    return preds


def diagnostics(rows):
    result=score_binary(rows)
    pos=[p for p,y in rows if y]; neg=[p for p,y in rows if not y]
    result.update(events=len(pos),mean_event_probability=fsum(pos)/len(pos) if pos else None,
                  mean_non_event_probability=fsum(neg)/len(neg) if neg else None,
                  event_brier_contribution=fsum((1-p)**2 for p in pos)/len(rows),
                  non_event_brier_contribution=fsum(p*p for p in neg)/len(rows))
    return result


def cluster_bootstrap(folds, chosen, reps=5000):
    # Gameweek-block bootstrap; only six independent time blocks, illustrative
    # not a definitive confidence interval for serially dependent players.
    rng=random.Random(20261220)
    diffs=[]
    n=len(folds)
    fold_diffs = []
    for fold in folds:
        left,right=fold[chosen],fold["pooled"]
        if len(left)!=len(right) or any(y!=y2 for (_,y),(_,y2) in zip(left,right)):
            raise ValueError("Unmatched bootstrap observations")
        d=fsum((a-y)**2-(b-y)**2 for (a,y),(b,y2) in zip(left,right))
        fold_diffs.append((d,len(fold[chosen])))
    for _ in range(reps):
        sample=[fold_diffs[rng.randrange(n)] for _ in range(n)]
        diffs.append(fsum(x[0] for x in sample)/sum(x[1] for x in sample))
    diffs.sort()
    return {"replicates":reps,"seed":20261220,"lower_2_5":diffs[int(.025*reps)],"upper_97_5":diffs[int(.975*reps)],
            "blocks":n,"illustrative_only":True}


def evaluate(rounds):
    hist=defaultdict(list); folds={}; details={}
    for gw in range(1,16):
        obs=rounds[gw]
        if gw>=4:
            predictions=forecast(hist,gw)
            ids=sorted(set(predictions["pooled"]) & obs.keys())
            folds[gw]={mode:[(predictions[mode][pid],obs[pid]["total_points"]>=15) for pid in ids] for mode in MODES}
            details[gw]=[{"player_id":pid,"points":obs[pid]["total_points"],"minutes":obs[pid]["minutes"],
                          "prior_15_hauls":sum(s["total_points"]>=15 for _,s in hist[pid]),
                          "prior_10_hauls":sum(s["total_points"]>=10 for _,s in hist[pid]),
                          "probabilities":{m:predictions[m][pid] for m in MODES}}
                         for pid in ids if obs[pid]["total_points"]>=15]
        for pid,s in obs.items(): hist[pid].append((gw,s))
    def aggregate(period):
        return {m:diagnostics([pair for gw in period for pair in folds[gw][m]]) for m in MODES}
    train=aggregate(TRAIN)
    admissible=[m for m in CANDIDATES if train[m]["brier"]<train["pooled"]["brier"] and train[m]["log_loss"]<train["pooled"]["log_loss"]]
    chosen=min(admissible,key=lambda m:(train[m]["log_loss"],m)) if admissible else "pooled"
    review=aggregate(REVIEW)
    return {"scope":"retrospective_research_only","selection_gameweeks":list(TRAIN),"review_gameweeks":list(REVIEW),
            "cohort":"previously appeared players matched to official outcomes; no target roster features",
            "selection_rule":"candidate must beat pooled Brier and log loss in selection period; lowest log loss wins",
            "selected_before_review":chosen,"selection":train,"review":review,
            "review_folds":[{"gameweek":w,"metrics":{m:diagnostics(folds[w][m]) for m in MODES}} for w in REVIEW],
            "review_actual_hauls":[{"gameweek":w,"events":details[w]} for w in REVIEW],
            "selected_minus_pooled_brier_block_bootstrap":cluster_bootstrap([folds[w] for w in REVIEW],chosen)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--sha256",required=True)
    args=parser.parse_args()
    result=evaluate(load_rounds(args.archive.read_bytes(),args.sha256))
    result["archive_sha256"]=args.sha256
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=="__main__": main()
