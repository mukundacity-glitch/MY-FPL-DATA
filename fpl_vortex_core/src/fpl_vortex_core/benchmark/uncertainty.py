"""Split normalized conformal intervals, research-only.

Use disjoint chronological scale-fit and calibration sets of settled predictions.
Calibration is conditional on the same position, horizon and rules regime.
FPL points can be negative: never clip their lower interval to zero.
"""
import math
import numpy as np
from scipy.optimize import lsq_linear
from ..ingestion.point_in_time import instant


def _rows(rows,cutoff):
    clean=list(rows)
    if not clean:
        raise ValueError("Empty uncertainty evidence")
    for r in clean:
        if not instant(r["forecast_at"])<instant(r["deadline"])<instant(r["settled_at"])<cutoff:
            raise ValueError("Forecast/settlement chronology is invalid")
        if not all(math.isfinite(r[k]) for k in ("actual","predicted")):
            raise ValueError("Invalid forecast residual")
    return clean


def fit_interval(scale_rows,calibration_rows,*,deadline,alpha=.2):
    if not 0<alpha<1:
        raise ValueError("Invalid miscoverage probability")
    cutoff=instant(deadline)
    scale=_rows(scale_rows,cutoff)
    cal=_rows(calibration_rows,cutoff)
    if max(instant(r["settled_at"]) for r in scale)>=min(instant(r["forecast_at"]) for r in cal):
        raise ValueError("Scale and calibration periods must be chronological and disjoint")
    if len(scale)<20 or len(cal)<20:
        raise ValueError("Insufficient uncertainty evidence")
    groups={(r["position"],r["horizon"],r["rules_version"]) for r in scale+cal}
    if len(groups)!=1:
        raise ValueError("Mixed calibration cohort")
    def design(rows):
        return np.array([[1.,math.sqrt(max(0.,r["predicted"]))] for r in rows])
    def residuals(rows):
        return np.array([abs(r["actual"]-r["predicted"]) for r in rows])
    fit=lsq_linear(design(scale),residuals(scale),bounds=([.05,0.],[np.inf,np.inf]))
    if not fit.success:
        raise ValueError("Scale fit failed")
    normalized=residuals(cal)/(design(cal)@fit.x)
    rank=math.ceil((len(cal)+1)*(1-alpha))
    if rank>len(cal):
        raise ValueError("Too few calibration rows for finite interval")
    return dict(position=scale[0]["position"],horizon=scale[0]["horizon"],
                rules_version=scale[0]["rules_version"],alpha=alpha,
                scale=fit.x.tolist(),quantile=float(np.partition(normalized,rank-1)[rank-1]),
                calibration_rows=len(cal),calibrated_before=deadline)


def interval(model,predicted):
    if not math.isfinite(predicted):
        raise ValueError("Invalid point estimate")
    a,b=model["scale"]
    width=model["quantile"]*(a+b*math.sqrt(max(0.,predicted)))
    return predicted-width,predicted+width
