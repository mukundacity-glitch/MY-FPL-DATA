"""Legal FPL lineup helpers used by hub decision modules."""
from collections import Counter
from math import isfinite

SQUAD = {"GK": 2, "DEF": 5, "MID": 5, "FWD": 3}
XI_MIN = {"GK": 1, "DEF": 3, "MID": 2, "FWD": 1}
XI_MAX = {"GK": 1, "DEF": 5, "MID": 5, "FWD": 3}


def finite(value):
    return type(value) in (int, float) and isfinite(value)


def legal_squad(players):
    if len(players) != 15 or len({p["player_id"] for p in players}) != 15:
        raise ValueError("Squad must contain 15 unique players")
    positions = Counter(p["position"] for p in players)
    clubs = Counter(p["team_id"] for p in players)
    if positions != SQUAD or max(clubs.values()) > 3:
        raise ValueError("Illegal squad shape or club limit")
    return True


def best_lineup(players, points):
    """Enumerate legal XIs; maximize expected points then captain bonus."""
    by_id = {p["player_id"]: p for p in players}
    ids = [p["player_id"] for p in players]
    gks = [i for i in ids if by_id[i]["position"] == "GK"]
    defs = [i for i in ids if by_id[i]["position"] == "DEF"]
    mids = [i for i in ids if by_id[i]["position"] == "MID"]
    fwds = [i for i in ids if by_id[i]["position"] == "FWD"]
    best = None
    from itertools import combinations
    for gk in gks:
        for nd in range(3, 6):
            for nm in range(2, 6):
                nf = 10 - nd - nm
                if not 1 <= nf <= 3:
                    continue
                for dsel in combinations(defs, nd):
                    for msel in combinations(mids, nm):
                        for fsel in combinations(fwds, nf):
                            xi = (gk,) + dsel + msel + fsel
                            score = sum(points[i] for i in xi)
                            captain = max(xi, key=lambda i: (points[i], -i))
                            vice = max((i for i in xi if i != captain),
                                       key=lambda i: (points[i], -i))
                            total = score + points[captain]
                            key = (total, score, -captain)
                            if best is None or key > best[0]:
                                bench_gk = [i for i in gks if i != gk]
                                bench_out = [i for i in ids if i not in xi and i not in bench_gk]
                                bench_out.sort(key=lambda i: (-points[i], i))
                                best = (key, dict(xi=list(xi), bench=bench_gk + bench_out,
                                                  captain=captain, vice=vice,
                                                  xi_xpts=score, captain_adjusted_xpts=total))
    if best is None:
        raise ValueError("No legal XI")
    return best[1]


def selling_price(bought, current):
    if type(bought) is not int or type(current) is not int or bought < 1 or current < 1:
        raise ValueError("Invalid price")
    return current if current <= bought else bought + (current - bought) // 2
