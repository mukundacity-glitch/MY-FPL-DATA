"""Central price-change pressure from official FPL bootstrap transfer fields.

Consumers should read this signal instead of inventing a local rise/fall
formula. Missing transfer counters stay unavailable; they are never guessed.
"""
from math import isfinite


def _finite(value):
    return type(value) in (int, float) and isfinite(value)


def _int(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number


def pressure_band(net, ownership_percent, price_change_percent):
    if net is None:
        return "unavailable"
    owners = None
    if _finite(ownership_percent):
        owners = max(1.0, float(ownership_percent) * 10000.0)
    threshold = 25000.0 if owners is None else max(8000.0, 0.08 * owners)
    official = float(price_change_percent) if _finite(price_change_percent) else None
    if official is not None and official >= 100:
        return "confirmed_rise" if official >= 100 else "rise_pressure"
    if official is not None and official <= -100:
        return "confirmed_fall"
    if net >= threshold or (official is not None and official >= 80):
        return "rise_pressure"
    if net <= -threshold or (official is not None and official <= -80):
        return "fall_pressure"
    if net > 0:
        return "mild_rise"
    if net < 0:
        return "mild_fall"
    return "stable"


def player_price_signal(player):
    tin = _int(player.get("transfers_in_event"))
    tout = _int(player.get("transfers_out_event"))
    if tin is None or tout is None or tin < 0 or tout < 0:
        return dict(price_change_signal=None, price_change_status="unavailable",
                    net_transfers_event=None, transfers_in_event=tin,
                    transfers_out_event=tout, price_change_percent=player.get("price_change_percent"),
                    price_change_band="unavailable")
    net = tin - tout
    percent = player.get("price_change_percent")
    if percent is not None and not _finite(percent):
        try:
            percent = float(percent)
        except (TypeError, ValueError):
            percent = None
    band = pressure_band(net, player.get("ownership_percent"), percent)
    signal = dict(
        transfers_in_event=tin,
        transfers_out_event=tout,
        net_transfers_event=net,
        price_change_percent=percent,
        cost_change_event=player.get("cost_change_event"),
        price_change_band=band,
        price_change_status="official_bootstrap",
        price_change_signal=dict(
            net_transfers_event=net,
            transfers_in_event=tin,
            transfers_out_event=tout,
            velocity=net,
            band=band,
            price_change_percent=percent,
            source="official_fpl_bootstrap",
        ),
    )
    return signal


def apply_price_signals(roster):
    for player in roster:
        player.update(player_price_signal(player))
    return roster
