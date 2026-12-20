"""Research-only single-fixture points distributions and aligned residual covariance."""
from collections import Counter, defaultdict
from math import exp, fsum, isclose, isfinite, log, sqrt
from types import MappingProxyType

from .haul_ladder import EMPIRICAL_HALF_LIFE, EMPIRICAL_PRIOR, candidate_haul_probabilities

BUCKETS = (0, 10, 15)
COVARIANCE_SHRINKAGE = 0.5
MIN_RESIDUAL_SCENARIOS = 4
MEAN_TOLERANCE = 1e-9


def _bucket(points):
    return 15 if points >= 15 else 10 if points >= 10 else 0


def _moments(pmf):
    if not pmf or any(
        type(score) is not int or type(p) not in (int, float) or not 0 <= p <= 1
        for score, p in pmf.items()
    ) or not isclose(fsum(pmf.values()), 1.0, rel_tol=0, abs_tol=1e-12):
        raise ValueError("Invalid integer points distribution")
    mean = fsum(points * prob for points, prob in pmf.items())
    variance = fsum(prob * (points - mean) ** 2 for points, prob in pmf.items())
    if not isfinite(mean) or not isfinite(variance):
        raise ValueError("Nonfinite distribution moments")
    return mean, variance


def _historical_weights(history_by_player, target_gameweek):
    pool = Counter(
        row["total_points"] for history in history_by_player.values() for _, row in history
    )
    number = sum(pool.values())
    prior = {score: EMPIRICAL_PRIOR * n / number for score, n in pool.items()}
    history_weights = {}
    for pid, history in history_by_player.items():
        weights = defaultdict(float, prior)
        for gw, row in history:
            weights[row["total_points"]] += 2.0 ** (-(target_gameweek - 1 - gw) / EMPIRICAL_HALF_LIFE)
        history_weights[pid] = dict(sorted(weights.items()))
    return history_weights


def _tilted_buckets(weights, masses, tilt):
    pmf = {}
    for band, mass in masses.items():
        if not mass:
            continue
        scores = weights[band]
        anchor = max(scores) if tilt >= 0 else min(scores)
        logits = {score: log(weight) + tilt * (score - anchor) for score, weight in scores.items()}
        high = max(logits.values())
        ratios = {score: exp(logit - high) for score, logit in logits.items()}
        total = fsum(ratios.values())
        pmf.update({score: mass * ratio / total for score, ratio in ratios.items()})
    return dict(sorted(pmf.items()))


def _condition(weights, masses, target):
    bands = defaultdict(dict)
    for points, weight in weights.items():
        bands[_bucket(points)][points] = weight
    active = [band for band in BUCKETS if masses[band] > 0]
    if any(not bands[band] for band in active):
        raise ValueError("Positive tail mass has no historical score support")
    if target is None:
        return _tilted_buckets(bands, masses, 0.0)
    if type(target) not in (float, int) or not isfinite(target):
        raise ValueError("Expected points must be a finite number")
    lower = fsum(masses[band] * min(bands[band]) for band in active)
    upper = fsum(masses[band] * max(bands[band]) for band in active)
    if target < lower - MEAN_TOLERANCE or target > upper + MEAN_TOLERANCE:
        raise ValueError("Expected points incompatible with score support and fixed haul masses")
    if isclose(target, lower, rel_tol=0, abs_tol=MEAN_TOLERANCE):
        return {min(bands[band]): masses[band] for band in active}
    if isclose(target, upper, rel_tol=0, abs_tol=MEAN_TOLERANCE):
        return {max(bands[band]): masses[band] for band in active}
    lo, hi = -1.0, 1.0
    def mean_at(tilt):
        pmf = _tilted_buckets(bands, masses, tilt)
        return fsum(score * p for score, p in pmf.items())
    for _ in range(30):
        if mean_at(lo) <= target <= mean_at(hi):
            break
        lo *= 2
        hi *= 2
    else:
        raise ValueError("Expected points could not be reconciled")
    for _ in range(64):
        mid = (lo + hi) / 2
        if mean_at(mid) < target:
            lo = mid
        else:
            hi = mid
    pmf = _tilted_buckets(bands, masses, (lo + hi) / 2)
    if not isclose(_moments(pmf)[0], target, rel_tol=0, abs_tol=MEAN_TOLERANCE):
        raise ValueError("Expected points did not reconcile")
    return pmf


def candidate_points_distributions(
    history_by_player, target_gameweek, *, single_fixture_round, expected_points=None
):
    """Return immutable PMFs that preserve 10+/15+ masses and optional canonical xPts.

    Expected points, if supplied, must cover the same cohort and the same
    single-fixture edition. Impossible means raise and require an unavailable
    diagnostic. Historical point values and inputs need official fixture attribution.
    """
    tails = candidate_haul_probabilities(
        history_by_player, target_gameweek, single_fixture_round=single_fixture_round
    )
    if expected_points is not None and set(expected_points) != set(tails):
        raise ValueError("Expected points and distribution cohorts differ")
    weights = _historical_weights(history_by_player, target_gameweek)
    distributions = {}
    for pid, tail in tails.items():
        p10 = tail["haul_10_probability"]
        p15 = tail["haul_15_probability"]
        masses = {0: 1 - p10, 10: p10 - p15, 15: p15}
        target = None if expected_points is None else expected_points[pid]
        if expected_points is not None and target is None:
            raise ValueError("Missing expected points")
        pmf = _condition(weights[pid], masses, target)
        mean, variance = _moments(pmf)
        distributions[pid] = MappingProxyType({
            "pmf": MappingProxyType(pmf), "expected_points": mean, "variance": variance,
        })
    return MappingProxyType(distributions)


def candidate_points_covariance(marginal_pmfs, aligned_residuals, *, target_gameweek):
    """Return a PSD covariance matrix with each points PMF variance on its diagonal.

    Each (gameweek, residual mapping) row represents one earlier origin for every player.
    Align observations and verify edition, fixture scope, and chronology upstream.
    A missing residual or unidentified nonzero-variance correlation raises.
    The order of rows is the verified origin order; players are ordered by ID.
    """
    if not marginal_pmfs or any(type(pid) is not int or pid <= 0 for pid in marginal_pmfs):
        raise ValueError("Invalid covariance player IDs")
    ids = tuple(sorted(marginal_pmfs))
    id_set = set(ids)
    if type(target_gameweek) is not int or not 2 <= target_gameweek <= 38:
        raise ValueError("Invalid covariance target gameweek")
    dated_rows = tuple(aligned_residuals)
    previous = 0
    for gameweek, _ in dated_rows:
        if type(gameweek) is not int or not previous < gameweek < target_gameweek:
            raise ValueError("Residual gameweeks must be strictly chronological and pre-target")
        previous = gameweek
    residuals = tuple(row for _, row in dated_rows)
    if len(residuals) < MIN_RESIDUAL_SCENARIOS:
        raise ValueError("Insufficient aligned residual scenarios")
    for row in residuals:
        if set(row) != id_set or any(
            type(v) not in (int, float) or not isfinite(v) for v in row.values()
        ):
            raise ValueError("Incomplete or invalid aligned residuals")
    variances = {pid: _moments(marginal_pmfs[pid])[1] for pid in ids}
    columns = {}
    for pid in ids:
        if variances[pid] == 0:
            columns[pid] = (0.0,) * len(residuals)
            continue
        mean = fsum(row[pid] for row in residuals) / len(residuals)
        centered = [row[pid] - mean for row in residuals]
        norm = sqrt(fsum(v * v for v in centered))
        if not isfinite(norm) or norm == 0:
            raise ValueError("Unidentified correlation for a nonconstant forecast")
        scale = sqrt(variances[pid]) / norm
        columns[pid] = tuple(v * scale for v in centered)
    result = [[0.0] * len(ids) for _ in ids]
    for i, a in enumerate(ids):
        result[i][i] = variances[a]
        for j in range(i):
            b = ids[j]
            value = (1.0 - COVARIANCE_SHRINKAGE) * fsum(
                x * y for x, y in zip(columns[a], columns[b], strict=True)
            )
            result[i][j] = result[j][i] = value
    return MappingProxyType({
        "player_ids": ids, "covariance": tuple(tuple(row) for row in result),
    })
