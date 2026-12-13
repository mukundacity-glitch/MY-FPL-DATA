"""Private, bounded expected-points planning; no account or publishing side effects.

Price forecasts are not available: all acquisition/selling calculations assume
the observed edition's prices remain unchanged. The search is approximate.
"""
from collections import Counter
from itertools import combinations
from math import isfinite, fsum
from ..benchmark.transfer_replay import selling_price
from ..contracts.fpl_scoring import transfer_hit_points

QUOTAS = dict(GK=2, DEF=5, MID=5, FWD=3)
CHIPS = ("wildcard", "free_hit", "bench_boost", "triple_captain")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def integer(value, minimum, maximum=None):
    require(type(value) is int and value >= minimum and
            (maximum is None or value <= maximum), "Invalid integer input")
    return value


def legal(ids, market):
    return (len(ids) == len(set(ids)) == 15 and
            Counter(market[i]["position"] for i in ids) == QUOTAS and
            max(Counter(market[i]["team_id"] for i in ids).values()) <= 3)


def lineup(ids, market, points, chip):
    ordered = {p: sorted((i for i in ids if market[i]["position"] == p),
                         key=lambda i: (-points[i], i)) for p in QUOTAS}
    options = []
    for d in range(3, 6):
        for m in range(2, 6):
            f = 10-d-m
            if not 1 <= f <= 3:
                continue
            xi = tuple(ordered["GK"][:1]+ordered["DEF"][:d]+
                       ordered["MID"][:m]+ordered["FWD"][:f])
            captain, vice = sorted(xi, key=lambda i: (-points[i], i))[:2]
            bench = tuple(sorted(set(ids)-set(xi), key=lambda i:
                          (market[i]["position"] != "GK", -points[i], i)))
            base = fsum(points[i] for i in (ids if chip == "bench_boost" else xi))
            score = base + points[captain]*(2 if chip == "triple_captain" else 1)
            options.append((score, xi, bench, captain, vice))
    return max(options, key=lambda x: (x[0], tuple(-i for i in x[1])))


def _exchange(holdings, bank, outgoing, incoming, market):
    old = dict(holdings)
    require(len(outgoing) == len(incoming) and len(set(outgoing)) == len(outgoing)
            and len(set(incoming)) == len(incoming) and set(outgoing) <= old.keys()
            and not set(incoming) & old.keys(), "Invalid net transfer batch")
    if Counter(market[i]["position"] for i in outgoing) != Counter(
            market[i]["position"] for i in incoming):
        return None
    cash = bank + sum(selling_price(old[i], market[i]["price_tenths"]) for i in outgoing)
    cash -= sum(market[i]["price_tenths"] for i in incoming)
    nxt = {i: v for i, v in old.items() if i not in outgoing}
    nxt.update((i, market[i]["price_tenths"]) for i in incoming)
    if cash < 0 or not legal(tuple(nxt), market):
        return None
    return tuple(sorted(nxt.items())), cash


def plan_routes(state, market, forecasts, *, weeks, chip_squads=None,
                beam_width=12, candidates_per_position=6, max_transfers=2):
    """Enumerate roll, one/two-transfer, BB/TC and supplied WC/FH squad routes.

    Forecasts: {gameweek: {player_id: canonical analytical expected points}}.
    State is caller-verified, includes original purchase prices (tenths), bank,
    free transfers and complete prior chip history. A digest is not proof of
    authentication. All outputs are private scenario estimates, not rank odds.
    """
    weeks = tuple(weeks)
    require(state["season"] == "2026-27" and 2 <= state["gameweek"] <= 38 and
            1 <= len(weeks) <= 10 and weeks == tuple(range(state["gameweek"],
            state["gameweek"]+len(weeks))) and weeks[-1] <= 38, "Unsupported horizon")
    integer(beam_width, 1, 50)
    integer(candidates_per_position, 1, 20)
    integer(max_transfers, 0, 2)
    bank = integer(state["bank_tenths"], 0)
    free = integer(state["free_transfers"], 1, 5)
    holdings = tuple(sorted((integer(i, 1), integer(p, 1)) for i,p in state["squad"]))
    for i, p in market.items():
        integer(i, 1)
        integer(p["team_id"], 1)
        integer(p["price_tenths"], 1)
        require(p["position"] in QUOTAS, "Unknown position")
    require(set(i for i,_ in holdings) <= market.keys() and
            legal(tuple(i for i,_ in holdings), market), "Illegal starting squad")
    require(set(forecasts) == set(weeks), "Incomplete forecast horizon")
    eligible = set.intersection(*(set(forecasts[g]) for g in weeks))
    require(eligible <= market.keys() and set(i for i,_ in holdings) <= eligible,
            "Missing held-player projections")
    for g in weeks:
        require(all(type(x) in (int, float) and isfinite(x)
                    for x in forecasts[g].values()), "Nonfinite forecast")
    history = tuple(sorted((x["gameweek"], x["chip"]) for x in state["used_chips"]))
    used = set()
    for g,c in history:
        integer(g, 1, weeks[0]-1)
        require(c in CHIPS and (g != 1 or c not in ("free_hit", "wildcard"))
                and (g >= 20,c) not in used, "Illegal historical chip")
        used.add((g >= 20,c))
    require(len({g for g,_ in history}) == len(history) and
            not any((g-1,"free_hit") in history for g,c in history if c == "free_hit"),
            "Conflicting historical chips")
    chip_squads = chip_squads or {}
    # Keep separate beams for first-round decisions, so rolling is not lost
    # when another first action has a higher immediate expected score.
    beams = [(0.0, holdings, bank, free, history, ())]
    counts = []
    for gw in weeks:
        remaining = weeks[weeks.index(gw):]
        shortlist = {p: sorted((i for i in eligible if market[i]["position"] == p),
                         key=lambda i: (-fsum(forecasts[g][i] for g in remaining), i))
                         for p in QUOTAS}
        groups = {}
        considered = 0
        for score, owned, cash, ft, past, route in beams:
            ids = tuple(i for i,_ in owned)
            pool = {p: [i for i in shortlist[p] if i not in ids][:candidates_per_position]
                    for p in QUOTAS}
            batches = [((),())]
            swaps = [(i,j) for i in ids for j in pool[market[i]["position"]]]
            if max_transfers >= 1:
                batches.extend(((i,),(j,)) for i,j in swaps)
            if max_transfers >= 2:
                for (a,b),(c,d) in combinations(swaps,2):
                    if a != c and b != d:
                        batches.append((tuple(sorted((a,c))),tuple(sorted((b,d)))))
            variants = []
            for out,inc in sorted(set(batches)):
                trade = _exchange(owned,cash,out,inc,market)
                if trade is not None:
                    variants.append((out,inc,trade,None))
            # The WC/FH candidates must be supplied by the canonical acquisition
            # solver. No claim that a generic supplied draft is personal-optimal.
            for chip in ("wildcard","free_hit"):
                for draft in chip_squads.get(gw,{}).get(chip,[]):
                    require(set(draft) <= eligible and legal(tuple(draft),market),
                            "Illegal supplied chip squad")
                    out,inc = tuple(sorted(set(ids)-set(draft))),tuple(sorted(set(draft)-set(ids)))
                    trade = _exchange(owned,cash,out,inc,market)
                    if trade is not None:
                        variants.append((out,inc,trade,chip))
            for out,inc,(new_owned,new_cash),acquisition_chip in variants:
                available = [acquisition_chip] if acquisition_chip else [None,"bench_boost","triple_captain"]
                for chip in available:
                    if chip and (any(c == chip and (g >= 20) == (gw >= 20) for g,c in past)
                                 or chip == "free_hit" and (gw-1,"free_hit") in past):
                        continue
                    value,xi,bench,cap,vice = lineup(tuple(i for i,_ in new_owned),market,forecasts[gw],chip)
                    hits = transfer_hit_points(state["season"],len(out),ft,chip=chip)
                    nxt_owned,nxt_cash = (owned,cash) if chip == "free_hit" else (new_owned,new_cash)
                    nxt_ft = ft if chip in ("wildcard","free_hit") else min(5,max(0,ft-len(out))+1)
                    nxt_past = past+((gw,chip),) if chip else past
                    step = dict(gameweek=gw,chip=chip,transfers=[dict(out=i,incoming=j)
                        for i,j in zip(sorted(out,key=lambda x:(market[x]["position"],x)),
                                       sorted(inc,key=lambda x:(market[x]["position"],x)))],
                        xi=list(xi),bench=list(bench),captain=cap,vice=vice,
                        gross_xpts=value,hit_points=hits,net_xpts=value-hits,
                        bank_tenths=nxt_cash,next_free_transfers=nxt_ft)
                    first = route[0] if route else step
                    key = (first["chip"],len(first["transfers"]),first["hit_points"])
                    candidate = (score+value-hits,nxt_owned,nxt_cash,nxt_ft,nxt_past,route+(step,))
                    group = groups.setdefault(key,{})
                    identity = candidate[1:5]
                    if identity not in group or candidate[0] > group[identity][0]:
                        group[identity] = candidate
                    if len(group) > 2*beam_width:
                        retained = sorted(group.values(),key=lambda x:(-x[0],x[1],x[2]))[:beam_width]
                        groups[key] = {x[1:5]: x for x in retained}
                    considered += 1
        require(bool(groups),"No legal route")
        beams = []
        for group in groups.values():
            beams.extend(sorted(group.values(),key=lambda x:(-x[0],x[1],x[2]))[:beam_width])
        counts.append(considered)
    results = {}
    for score,_,_,_,_,steps in beams:
        first = steps[0]
        key = (first["chip"],len(first["transfers"]),first["hit_points"])
        if key not in results or score > results[key]["net_xpts"]:
            results[key] = dict(net_xpts=score,steps=list(steps))
    return dict(scope="private_bounded_expected_points_research",weeks=list(weeks),
                routes=sorted(results.values(),key=lambda x:-x["net_xpts"]),
                candidates_evaluated=counts,global_optimality=False,
                limitations=["Fixed observed prices; no future market model.",
                "Bounded shortlist and beam; at most two ordinary net transfers per round.",
                "Expected-XI scoring, no autosub or vice fallback expectation.",
                "WC/FH acquisition candidates supplied separately; not optimized here.",
                "No rank probability or automatic FPL account action."])
