"""Chronological held-out isotonic probability calibration, research only."""
from math import isfinite, fsum, log
from ..ingestion.point_in_time import instant
from .planner import require, integer


def _validate(rows, cohort):
    require(isinstance(rows,list) and bool(rows),"Missing historical rank cases")
    ids=set()
    for r in rows:
        require(r["case_id"] not in ids,"Duplicate case");ids.add(r["case_id"])
        require(all(r[k]==v for k,v in cohort.items()),"Mixed target/rules/model cohort")
        require(instant(r["forecast_at"])<instant(r["target_deadline"])<instant(r["settled_at"]),
                "Invalid historical chronology")
        p=r["raw_probability"]
        require(type(p) in (int,float) and isfinite(p) and 0<=p<=1
                and type(r["reached_target"]) is bool,"Invalid rank evidence")
    return ids


def fit(train, holdout, *, cohort, min_cases=100):
    """Fit monotone calibration only on training; assess on later untouched cases."""
    integer(min_cases,100)
    require(set(cohort)=={"target_rank","horizon","rules_version","model_version","field_scope"},
            "Incomplete calibration cohort")
    integer(cohort["target_rank"],1);integer(cohort["horizon"],1,10)
    a,b=_validate(train,cohort),_validate(holdout,cohort)
    require(not a&b and len(train)>=min_cases and len(holdout)>=min_cases,
            "Insufficient disjoint calibration evidence")
    require(max(instant(r["settled_at"]) for r in train)<min(instant(r["forecast_at"]) for r in holdout),
            "Training settlement overlaps held-out forecasts")
    for rows in (train,holdout):
        require(len({r["reached_target"] for r in rows})==2
                and len({r["target_deadline"] for r in rows})>=10,
                "Need both outcomes and at least ten independent target deadlines per split")
    grouped={}
    for r in train:
        p=r["raw_probability"];n,y=grouped.get(p,(0,0))
        grouped[p]=(n+1,y+int(r["reached_target"]))
    blocks=[]
    for p,(n,y) in sorted(grouped.items()):
        blocks.append([p,p,n,y])
        while len(blocks)>1 and blocks[-2][3]/blocks[-2][2]>blocks[-1][3]/blocks[-1][2]:
            a,b=blocks[-2:];blocks[-2:]=[[a[0],b[1],a[2]+b[2],a[3]+b[3]]]
    model=dict(cohort=cohort,blocks=[dict(lower=a,upper=b,p=y/n,n=n) for a,b,n,y in blocks],
               latest_settlement=max(train+holdout,key=lambda r:instant(r["settled_at"]))["settled_at"])
    pairs=[(r["raw_probability"],predict(model,r["raw_probability"]),int(r["reached_target"])) for r in holdout]
    def metric(k):
        return dict(brier=fsum((r[k]-r[2])**2 for r in pairs)/len(pairs),
                    log_loss=-fsum(r[2]*log(max(r[k],1e-12))+(1-r[2])*log(max(1-r[k],1e-12))
                                  for r in pairs)/len(pairs))
    base,cal=metric(0),metric(1)
    return dict(**model,training_count=len(train),holdout_count=len(holdout),
                raw_holdout=base,calibrated_holdout=cal,
                improved_both=cal["brier"]<base["brier"] and cal["log_loss"]<base["log_loss"],
                scope="held_out_research_calibration",promotion_allowed=False)


def predict(model,p):
    require(type(p) in (int,float) and isfinite(p) and 0<=p<=1,"Invalid probability")
    blocks=model["blocks"]
    require(bool(blocks),"Missing calibration blocks")
    for b in blocks:
        if p<=b["upper"]:return b["p"]
    return blocks[-1]["p"]
