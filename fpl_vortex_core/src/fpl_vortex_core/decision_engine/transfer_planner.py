"""Personalized multi-Gameweek transfer and hit planner.

Uses published expected points only. Roll-versus-move valuation compares the
counted XI+captain points after hits with the option value of banking a free
transfer, capped at five. This is a hub decision module, not a consumer-side
forecast.
"""
from collections import Counter
from .lineup import SQUAD, best_lineup, finite, legal_squad, selling_price

HIT = 4
MAX_FT = 5
CANDIDATES_PER_POS = 8


def _index_forecasts(weekly, start, horizon):
    weeks = list(range(start, min(39, start + horizon)))
    table = {}
    for row in weekly:
        if row["gameweek"] not in weeks:
            continue
        if row.get("decision_ready") is False or row.get("coverage") == "pending":
            continue
        value = row.get("analytical_xpts", row.get("gameweek_expected_points"))
        if not finite(value):
            continue
        table[row["player_id"], row["gameweek"]] = float(value)
    return weeks, table


def _points(pid, gw, table):
    return table.get((pid, gw), 0.0)


def _market_index(market):
    out = {}
    for row in market:
        pid = row["player_id"]
        if pid in out:
            raise ValueError("Duplicate market player")
        if row["position"] not in SQUAD or type(row["team_id"]) is not int:
            raise ValueError("Invalid market row")
        price = row.get("price_tenths", row.get("now_cost"))
        if type(price) is not int or price < 1:
            raise ValueError("Invalid market price")
        out[pid] = dict(player_id=pid, position=row["position"], team_id=row["team_id"],
                        price_tenths=price, player_name=row.get("player_name", str(pid)))
    return out


def _candidates(market, squad_ids, weeks, table):
    pool = {pid: market[pid] for pid in squad_ids}
    for pos in SQUAD:
        ranked = sorted((p for p in market.values() if p["position"] == pos),
                        key=lambda p: (-sum(_points(p["player_id"], gw, table) for gw in weeks),
                                       p["price_tenths"], p["player_id"]))
        for row in ranked[:CANDIDATES_PER_POS]:
            pool[row["player_id"]] = row
    return pool


def _club_ok(ids, market):
    return max(Counter(market[i]["team_id"] for i in ids).values()) <= 3


def _shape_ok(ids, market):
    return Counter(market[i]["position"] for i in ids) == SQUAD


def _evaluate(ids, gw, table, market):
    players = [market[i] for i in ids]
    points = {i: _points(i, gw, table) for i in ids}
    return best_lineup(players, points)


def _best_moves(squad, bank, selling, market, pool, gw, table, n_moves):
    owned = list(squad)
    best = None
    outs = owned if n_moves else [None]
    from itertools import combinations, product
    if n_moves == 0:
        lineup = _evaluate(owned, gw, table, market)
        return dict(squad=owned, bank=bank, selling=dict(selling), moves=[],
                    hits_cost=0, lineup=lineup, counted=lineup["captain_adjusted_xpts"])
    for out_ids in combinations(owned, n_moves):
        remain = [i for i in owned if i not in out_ids]
        budget = bank + sum(selling[i] for i in out_ids)
        slots = []
        for oid in out_ids:
            pos = market[oid]["position"]
            slots.append([p["player_id"] for p in pool.values()
                          if p["position"] == pos and p["player_id"] not in remain])
        for incoming in product(*slots):
            if len(set(incoming)) != n_moves or any(i in remain for i in incoming):
                continue
            new_ids = remain + list(incoming)
            if not _shape_ok(new_ids, market) or not _club_ok(new_ids, market):
                continue
            cost = sum(market[i]["price_tenths"] for i in incoming)
            if cost > budget:
                continue
            lineup = _evaluate(new_ids, gw, table, market)
            counted = lineup["captain_adjusted_xpts"]
            key = (counted, -cost, tuple(sorted(incoming)))
            if best is None or key > best[0]:
                new_selling = {i: selling[i] for i in remain}
                for i in incoming:
                    new_selling[i] = market[i]["price_tenths"]
                best = (key, dict(squad=new_ids, bank=budget - cost, selling=new_selling,
                                  moves=[dict(out=o, in_=n) for o, n in zip(out_ids, incoming)],
                                  hits_cost=0, lineup=lineup, counted=counted))
    return None if best is None else best[1]


def plan_transfers(*, squad, market, weekly, selling_prices, bank_tenths,
                   free_transfers, start_gameweek, horizon=5, chips_available=()):
    """Return a multi-GW roll-vs-move plan for one manager state."""
    if type(bank_tenths) is not int or bank_tenths < 0:
        raise ValueError("Invalid bank")
    if type(free_transfers) is not int or not 0 <= free_transfers <= MAX_FT:
        raise ValueError("Invalid free transfers")
    if type(horizon) is not int or not 1 <= horizon <= 8:
        raise ValueError("Invalid horizon")
    market = _market_index(market)
    squad_ids = [row["player_id"] if isinstance(row, dict) else int(row) for row in squad]
    if len(squad_ids) != 15 or len(set(squad_ids)) != 15:
        raise ValueError("Squad must contain 15 unique players")
    players = []
    selling = {}
    for pid in squad_ids:
        if pid not in market:
            raise ValueError("Squad player missing from market")
        players.append(market[pid])
        price = selling_prices[pid] if isinstance(selling_prices, dict) else None
        if type(price) is not int:
            raise ValueError("Selling price required for every squad player")
        selling[pid] = price
    legal_squad(players)
    weeks, table = _index_forecasts(weekly, start_gameweek, horizon)
    if not weeks:
        raise ValueError("No forecast weeks available")
    pool = _candidates(market, squad_ids, weeks, table)
    ft = free_transfers
    current = list(squad_ids)
    plan = []
    total = 0.0
    chips = set(chips_available or ())
    for i, gw in enumerate(weeks):
        options = []
        for n in range(0, 3):
            move = _best_moves(current, bank_tenths, selling, market, pool, gw, table, n)
            if move is None:
                continue
            hits = 0 if n <= ft else HIT * (n - ft)
            future_ft = min(MAX_FT, (ft - min(ft, n)) + 1)
            roll_bonus = 0.35 * future_ft if n == 0 else 0.0
            # Hits are justified only when counted points recover the cost.
            value = move["counted"] - hits + roll_bonus
            options.append((value, -hits, -n, dict(move, transfers=n, hits=hits,
                                                   free_transfers_before=ft,
                                                   free_transfers_after=future_ft,
                                                   counted_after_hits=move["counted"] - hits,
                                                   roll_option_value=roll_bonus)))
        if not options:
            raise ValueError("No legal transfer option")
        chosen = max(options, key=lambda item: item[:3])[3]
        if "free_hit" in chips and chosen["transfers"] == 0:
            chosen["chip_note"] = "Free Hit remains available; planner scores permanent transfers only"
        current = chosen["squad"]
        bank_tenths = chosen["bank"]
        selling = chosen["selling"]
        ft = chosen["free_transfers_after"]
        total += chosen["counted_after_hits"]
        plan.append(dict(gameweek=gw, transfers=chosen["transfers"], hits=chosen["hits"],
                         moves=chosen["moves"], bank_tenths=bank_tenths,
                         free_transfers_after=ft, captain=chosen["lineup"]["captain"],
                         vice=chosen["lineup"]["vice"], xi=chosen["lineup"]["xi"],
                         bench=chosen["lineup"]["bench"],
                         counted_points=chosen["counted_after_hits"],
                         rolled=chosen["transfers"] == 0,
                         roll_option_value=chosen["roll_option_value"]))
        pool = _candidates(market, current, weeks[i:], table)
    return dict(status="ready", personalized=True, start_gameweek=start_gameweek,
                horizon=weeks, total_counted_points=total, weeks=plan,
                remaining_bank_tenths=bank_tenths, remaining_free_transfers=ft,
                chips_available=sorted(chips),
                valuation="counted_xi_plus_captain_minus_hits_with_roll_option")
