"""Conditional empirical rank scenarios, never a fabricated calibrated forecast."""
from math import isfinite, sqrt


def conditional_top_rank(*, current_points, target_rank, scenarios):
    """Each joint draw contains own future net points and the simulated
    target-rank final points cutoff from the same draw. Shared player/fixture
    outcomes must be generated upstream. Tie cases count as not guaranteed.
    This function does not generate or validate a field-population model.
    """
    if type(current_points) is not int or type(target_rank) is not int or target_rank < 1:
        raise ValueError("Invalid rank target or points")
    if not isinstance(scenarios,list) or len(scenarios) < 100:
        raise ValueError("At least 100 joint scenarios required")
    margins = []
    for row in scenarios:
        a,b = row["own_future_net_points"],row["target_final_points"]
        if any(type(x) not in (int,float) or not isfinite(x) for x in (a,b)):
            raise ValueError("Invalid joint scenario")
        margins.append(current_points+a-b)
    n = len(margins)
    wins = sum(x>0 for x in margins)
    ties = sum(x==0 for x in margins)
    p = wins/n
    z = 1.959963984540054
    den = 1+z*z/n
    center = (p+z*z/(2*n))/den
    radius = z*sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    return dict(scope="conditional_scenarios_only",target_rank=target_rank,
                draws=n,strict_success_fraction=p,tie_fraction=ties/n,
                iid_monte_carlo_wilson_interval=[max(0,center-radius),min(1,center+radius)],
                calibrated_rank_probability=None,
                limitations=["Conditional on supplied joint draws; not population calibration.",
                             "Interval assumes independent draws; excludes model error."])
