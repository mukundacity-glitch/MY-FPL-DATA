"""Match-wide FPL bonus allocation and a historical BPS research candidate."""

from bisect import bisect_right
from collections import defaultdict
from itertools import groupby
from math import fsum
from random import Random
from types import MappingProxyType

SCENARIOS = 1024
HALF_LIFE = 4.0
EMPIRICAL_PRIOR = 3.0
MIN_PLAYERS_PER_CLUB = 11


def _valid_id(value):
    return type(value) is int and value > 0


def allocate_fixture_bonus(bps_by_player):
    """Award bonus using competition ranks on a complete fixture BPS table.

    Players at equal BPS share the same rank. The next rank skips the size of
    the tie. The caller must supply final or explicitly scenario-attributed BPS.
    """
    if len(bps_by_player) < 3 or any(
        not _valid_id(pid) or type(score) is not int for pid, score in bps_by_player.items()
    ):
        raise ValueError("A fixture requires at least three valid signed BPS scores")
    result = dict.fromkeys(sorted(bps_by_player), 0)
    ordered = sorted(result, key=bps_by_player.__getitem__, reverse=True)
    placed = 0
    for _, players in groupby(ordered, key=bps_by_player.__getitem__):
        points = 3 - placed
        if points <= 0:
            break
        group = list(players)
        for pid in group:
            result[pid] = points
        placed += len(group)
    return MappingProxyType(result)


def _count_table(probabilities):
    """Probability of each number of remaining appearances for each suffix."""
    table = [[1.0]]
    for p in reversed(probabilities):
        tail = table[-1]
        row = [0.0] * (len(tail) + 1)
        for k, weight in enumerate(tail):
            row[k] += (1 - p) * weight
            row[k + 1] += p * weight
        table.append(row)
    return table[::-1]


def _team_sampler(players, weights):
    probabilities = [weights[pid] for pid in players]
    suffixes = _count_table(probabilities)
    if not fsum(suffixes[0][MIN_PLAYERS_PER_CLUB:]):
        raise ValueError("Club appearance weights cannot field eleven")

    def sample(rng):
        selected = []
        for i, (pid, p) in enumerate(zip(players, probabilities, strict=True)):
            remaining = suffixes[i + 1]
            needed = max(0, MIN_PLAYERS_PER_CLUB - len(selected))
            on = p * fsum(remaining[max(0, needed - 1):])
            off = (1 - p) * fsum(remaining[needed:])
            if rng.random() * (on + off) < on:
                selected.append(pid)
        return selected
    return sample


def _score_samplers(history, target_gameweek):
    pool = defaultdict(float)
    profiles = {}
    for pid in sorted(history):
        scores = defaultdict(float)
        previous = 0
        for gw, bps in history[pid]:
            if type(gw) is not int or not previous < gw < target_gameweek or type(bps) is not int:
                raise ValueError("BPS history requires ordered prior single-fixture scores")
            weight = 2.0 ** (-(target_gameweek - 1 - gw) / HALF_LIFE)
            pool[bps] += weight
            scores[bps] += weight
            previous = gw
        if not scores:
            raise ValueError("Missing attributed player BPS history")
        profiles[pid] = scores
    pool_total = fsum(pool.values())
    samplers = {}
    for pid, item in profiles.items():
        cumulative = []
        total = 0.0
        values = sorted(pool)
        for score in values:
            total += item[score] + EMPIRICAL_PRIOR * pool[score] / pool_total
            cumulative.append(total)
        samplers[pid] = (values, cumulative)
    return samplers


def candidate_fixture_bonus(team_players, appearance_weights, bps_history, *, fixture_id, target_gameweek):
    """Estimate BPS and bonus by simulating a pre-deadline two-club cohort.

    Supply the complete modeling cohort for each club, historical signed BPS
    observations on confirmed appearances, and pre-deadline appearance weights.
    The joint scenarios condition on each club fielding at least eleven. Players
    sampled as absent receive no BPS contribution or bonus. BPS draws conditional
    on appearance are independent, while awards compete within each scenario.
    """
    if not _valid_id(fixture_id) or type(target_gameweek) is not int or not 2 <= target_gameweek <= 38:
        raise ValueError("Invalid fixture or target gameweek")
    if len(team_players) != 2 or any(not _valid_id(t) for t in team_players):
        raise ValueError("Expected exactly two fixture club IDs")
    teams = [tuple(pids) for _, pids in sorted(team_players.items())]
    all_players = [pid for club in teams for pid in club]
    if any(not _valid_id(pid) for pid in all_players) or len(set(all_players)) != len(all_players):
        raise ValueError("Duplicate or invalid fixture player ID")
    ids = sorted(all_players)
    if any(len(p) < MIN_PLAYERS_PER_CLUB for p in teams) or set(ids) != set(appearance_weights) or set(ids) != set(bps_history):
        raise ValueError("Incomplete fixture cohort, weights, or history")
    if any(type(p) not in (int, float) or not 0 <= p <= 1 for p in appearance_weights.values()):
        raise ValueError("Invalid fixture appearance weight")
    samplers = _score_samplers(bps_history, target_gameweek)
    select_teams = [_team_sampler(sorted(pids), appearance_weights) for pids in teams]
    bonus_hist = {pid: [0, 0, 0, 0] for pid in ids}
    bps_sum = dict.fromkeys(ids, 0)
    appearances = dict.fromkeys(ids, 0)
    rng = Random(f"vortex-bps-v1:{target_gameweek}:{fixture_id}")
    for _ in range(SCENARIOS):
        scores = {}
        for sample in select_teams:
            for pid in sample(rng):
                values, cumulative = samplers[pid]
                draw = rng.random() * cumulative[-1]
                scores[pid] = values[min(bisect_right(cumulative, draw), len(values)-1)]
                bps_sum[pid] += scores[pid]
                appearances[pid] += 1
        for pid, bonus in allocate_fixture_bonus(scores).items():
            if bonus:
                bonus_hist[pid][bonus] += 1
    predictions = {}
    for pid, counts in bonus_hist.items():
        counts[0] = SCENARIOS - sum(counts[1:])
        predictions[pid] = MappingProxyType({
            "expected_bps": bps_sum[pid] / SCENARIOS,
            "appearance_probability": appearances[pid] / SCENARIOS,
            "bonus_probabilities": tuple(n / SCENARIOS for n in counts),
            "expected_bonus": sum(k*n for k, n in enumerate(counts)) / SCENARIOS,
        })
    return MappingProxyType(predictions)
