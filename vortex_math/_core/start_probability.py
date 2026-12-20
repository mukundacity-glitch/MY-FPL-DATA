"""Experimental probability of starting one fixture from settled start history."""

from math import fsum, isfinite


def candidate_start_probability(
    history, *, target_gameweek, prior_probability, prior_weight, half_life
):
    """Return a recency-weighted posterior mean for a single-fixture start.

    Each observation is (gameweek, started), where started is a bool.
    Callers must verify that each observation is attributable to one fixture.
    Absent observations are omitted; confirmed non-starts are explicit False.
    The prior and tuning parameters must come from earlier data only.
    """
    if type(target_gameweek) is not int or not 2 <= target_gameweek <= 38:
        raise ValueError("Invalid target gameweek")
    if (
        type(prior_probability) not in (int, float)
        or not 0 < prior_probability < 1
    ):
        raise ValueError("Prior probability must be strictly between zero and one")
    for name, value in (("prior_weight", prior_weight), ("half_life", half_life)):
        if type(value) not in (float, int) or not isfinite(value) or not 0 < value <= 38:
            raise ValueError(f"Invalid {name}")
    weighted_starts = []
    weights = []
    previous = 0
    for gameweek, started in history:
        if type(gameweek) is not int or not previous < gameweek < target_gameweek:
            raise ValueError("History must be strictly chronological and pre-target")
        if type(started) is not bool:
            raise ValueError("Started must be a verified boolean outcome")
        previous = gameweek
        weight = 2.0 ** (-(target_gameweek - gameweek - 1) / half_life)
        weights.append(weight)
        weighted_starts.append(weight if started else 0.0)
    if not weights:
        raise ValueError("Missing attributed start history")
    return (prior_weight * prior_probability + fsum(weighted_starts)) / (
        prior_weight + fsum(weights)
    )
