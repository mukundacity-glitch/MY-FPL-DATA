"""Research-only convex combination of two binary-event forecasts on identical rows.

Forecasts may be retrospective leakage-controlled replays. Neither the blend nor
the caller's supplied component predictions are authenticated by this utility.
No runtime selection or promotion is performed.
"""
from math import fsum, isfinite
from ..ingestion.point_in_time import instant


def _check(rows):
    clean, seen, blocks = [], set(), {}
    for r in rows:
        fold, ident = r["fold"], r["target_id"]
        if not isinstance(fold, str) or not fold or not isinstance(ident, str) or not ident or ident in seen:
            raise ValueError("Invalid or duplicate target identity")
        seen.add(ident)
        obs, deadline, kickoff, settled = [instant(r[k]) for k in ("forecast_as_of","deadline","kickoff","outcome_as_of")]
        if not obs < deadline <= kickoff < settled:
            raise ValueError("Forecast or settlement clock violates target chronology")
        if fold in blocks and blocks[fold] != (obs, deadline):
            raise ValueError("Origins in one fold do not share the same information cutoff")
        blocks[fold] = obs, deadline
        if type(r["actual"]) is not int or r["actual"] not in (0, 1):
            raise ValueError("Expected a settled binary target")
        a, b = r["p_a"], r["p_b"]
        if any(type(x) not in (int,float) or not isfinite(x) or not 0 <= x <= 1 for x in (a,b)):
            raise ValueError("Both finite probabilities required on same target")
        clean.append((fold,ident,obs,deadline,settled,a,b,r["actual"]))
    return clean


def benchmark(rows, *, validation_folds, test_folds):
    """Fit weight on settled validation only; freeze once before ANY test input.

    Call separately for each target, season-rule regime, horizon and pair of
    versioned base models. All targets must use stable global identities.
    """
    val, test = set(validation_folds), set(test_folds)
    if not val or not test or val & test:
        raise ValueError("Separate nonempty validation and test folds required")
    scored = _check(rows)
    if {r[0] for r in scored} != val | test:
        raise ValueError("Declared folds differ from the data")
    train = [r for r in scored if r[0] in val]
    held = [r for r in scored if r[0] in test]
    if max(r[4] for r in train) >= min(r[2] for r in held):
        raise ValueError("A validation outcome was not known before first test forecast")
    denom = fsum((a-b)**2 for *_,a,b,y in train)
    weight = min(1.,max(0., fsum((y-b)*(a-b) for *_,a,b,y in train) / denom)) if denom else 0.
    def metrics(rs):
        def brier(w):
            return fsum((w*a+(1-w)*b-y)**2 for *_,a,b,y in rs)/len(rs)
        return dict(rows=len(rs), component_a_brier=brier(1.), component_b_brier=brier(0.), ensemble_brier=brier(weight))
    return dict(weight_component_a=weight,weight_component_b=1.-weight,criterion="validation_brier",
                tie_policy="prefer_component_b",validation_folds=sorted(val),held_out_folds=sorted(test),
                validation=metrics(train),held_out=metrics(held),
                per_held_out_fold={f:metrics([r for r in held if r[0]==f]) for f in sorted(test)},
                status="research_only",promotion_allowed=False)
