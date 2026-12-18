"""Independent Phase 4 team-odds/FDR replay from frozen Phase 3 lambdas.

Standard-library implementation. No model fitting, live data or publication.
"""
from math import exp, fsum, isfinite, isclose


def _marginal(rate):
    if isinstance(rate, bool) or not isinstance(rate, (int, float)) or not isfinite(rate) or not 0 < rate <= 40:
        raise ValueError("outside supported team-goals domain (0,40]")
    p = [exp(-rate)]
    while len(p) < 9 or fsum(p) < 1 - 5e-15:
        if len(p) >= 180:
            raise ValueError("Poisson tail did not converge")
        p.append(p[-1] * rate / len(p))
    return p


def project(home, away):
    h, a = _marginal(home), _marginal(away)
    mass = fsum(h)*fsum(a)
    out = {"home_win_probability": fsum(x*fsum(a[:i]) for i,x in enumerate(h))/mass,
           "away_win_probability": fsum(x*fsum(h[:i]) for i,x in enumerate(a))/mass,
           "draw_probability": fsum(x*y for x,y in zip(h,a))/mass,
           "poisson_matrix_covered_mass_0_to_8": fsum(h[:9])*fsum(a[:9]),
           "both_teams_score_probability": (1-h[0])*(1-a[0])}
    total = home + away
    for k in (1,2):
        out[f"over_{k}_5_goals_probability"] = 1-exp(-total)*(1+total+(total**2/2 if k==2 else 0))
    clip = lambda x: max(1., min(5., x))
    for side, goals, opp, rate in (("home",h,a,home),("away",a,h,away)):
        out[side+"_scores_probability"] = 1-goals[0]
        out[side+"_scores_2plus_probability"] = 1-fsum(goals[:2])
        out[side+"_clean_sheet_probability"] = opp[0]
        for kind, value in (("attack", 1+4*(3.2-rate)/2.8),
                            ("defence", 1+4*(exp(-.4)-opp[0])/(exp(-.4)-exp(-3.2)))):
            key = kind+"_fdr_"+side
            v = out[key] = clip(value)
            out[key+"_colour_band"] = "Green" if v<2.5 else "Blue" if v<3 else "Grey" if v<4 else "Red"
    return out
