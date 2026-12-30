"""2026/27 archived website's additive chip scheduler; not an xPts model.

Reproduces planChipOpportunities in strategyEngine.ts sha256
29efb4198f8b219239816af314a61e25ded3a99130c7e333715a820ff775bca4.
Inputs are supplied incremental gains minus opportunity costs, never invented.
This ranks declared independent opportunities, not interacting squad changes.
"""
from math import floor, isfinite

CHIPS = ('wc', 'fh', 'bb', 'tc')


def _gw(v):
    return type(v) is int and 1 <= v <= 38


def _finite(v):
    return type(v) in (int, float) and isfinite(v)


def _bit(gw, chip):
    return 1 << ((0 if gw <= 19 else 4) + CHIPS.index(chip))


def plan_chip_opportunities(season, opportunities, previously_used=()):
    if season != "2026-27":
        raise ValueError("unsupported chip policy season")
    used, mask = {}, 0
    for use in previously_used:
        gw, chip = use['gw'], use['chip']
        if not _gw(gw) or chip not in CHIPS or gw in used or mask & _bit(gw,chip):
            raise ValueError("invalid booked gameweek or repeated chip")
        if chip == 'fh' and (gw == 1 or used.get(gw-1)=='fh' or used.get(gw+1)=='fh'):
            raise ValueError("invalid booked Free Hit")
        used[gw]=chip
        mask |= _bit(gw,chip)
    by_gw = {}
    for option in opportunities:
        gw, chip = option['gw'], option['chip']
        value, cost = option['estimatedIncrementalPoints'], option.get('costOfFutureOption')
        if cost is None:
            cost = 0
        if not _gw(gw) or chip not in CHIPS or not _finite(value) or not _finite(cost):
            raise ValueError("invalid opportunity")
        by_gw.setdefault(gw,[]).append((chip,float(value-cost)))
    states = {(mask,False):(0.,())}
    for gw in range(1,39):
        nxt={}
        def retain(key, score, plan):
            if key not in nxt or score > nxt[key][0]:
                nxt[key]=(score,plan)
        for (mask,previous_fh),(score,plan) in states.items():
            retain((mask,used.get(gw)=='fh'),score,plan)
            if gw in used:
                continue
            for chip,gain in by_gw.get(gw,()):
                bit=_bit(gw,chip)
                if gain <= 0 or mask & bit:
                    continue
                if chip=='fh' and (gw == 1 or previous_fh or used.get(gw+1)=='fh'):
                    continue
                retain((mask|bit,chip=='fh'),score+gain,plan+((gw,chip,gain),))
        states=nxt
    _,best=max(states.values(),key=lambda state:state[0])
    return [dict(gw=gw, chip=chip, netExpectedGain=floor(gain*100+.5)/100)
            for gw,chip,gain in best]
