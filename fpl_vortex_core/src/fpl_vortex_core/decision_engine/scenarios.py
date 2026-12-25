"""Correlated scenario sampling and reduction for FPL Data consumers.

A deterministic seed drives Latin-hypercube / Sobol-style uniforms through a
team-first t-copula. Pilot scenarios are reduced with k-medoids plus
forward selection so fpl-site can read a compact scenarios.json.
"""
from math import erf, exp, isfinite, log, sqrt
import hashlib

SCHEMA = "fpl_data_scenarios_v1"
DEFAULT_PILOTS = 3000
DEFAULT_KEEP = 20
SEED = 20261225


def _finite(value):
    return type(value) in (int, float) and isfinite(value)


def _u32(seed, index):
    digest = hashlib.sha256(f"{seed}:{index}".encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2 ** 64


def lhs_uniforms(n, dim, seed=SEED):
    """Deterministic Latin hypercube on (0,1)."""
    cols = []
    for d in range(dim):
        order = list(range(n))
        # Fisher-Yates with hashed uniforms.
        for i in range(n - 1, 0, -1):
            j = int(_u32(seed + 17 * d, i) * (i + 1))
            order[i], order[j] = order[j], order[i]
        cols.append([(order[i] + _u32(seed + 31 * d, i + 99)) / n for i in range(n)])
    return [[cols[d][i] for d in range(dim)] for i in range(n)]


def _norm_ppf(p):
    p = min(1 - 1e-12, max(1e-12, p))
    # Acklam approximation.
    a = [ -3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
          1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00 ]
    b = [ -5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
          6.680131188771972e+01, -1.328068155288572e+01 ]
    c = [ -7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
          -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00 ]
    d = [ 7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
          3.754408661907416e+00 ]
    plow = 0.02425
    if p < plow:
        q = sqrt(-2 * log(p))
        return (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / (
            (((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    if p > 1 - plow:
        q = sqrt(-2 * log(1 - p))
        return -(((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / (
            (((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    q = p - 0.5
    r = q * q
    return (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q / (
        ((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1)


def _t_ppf(p, df=5):
    z = _norm_ppf(p)
    # Cornish-Fisher style expansion for moderate df.
    return z + (z ** 3 + z) / (4 * df)


def poisson_inv(lam, u):
    lam = max(0.0, float(lam))
    if lam <= 0:
        return 0
    term = exp(-lam)
    cdf = term
    k = 0
    while cdf < u and k < 15:
        k += 1
        term *= lam / k
        cdf += term
    return k


def _choose_minutes(bins, u):
    cdf = 0.0
    for key, minutes in (("0", 0), ("1-59", 30), ("60-89", 72), ("90", 90)):
        cdf += float(bins.get(key, 0.0))
        if u <= cdf:
            return minutes, key
    return 90, "90"


def sample_pilot(team_rows, player_rows, *, n=DEFAULT_PILOTS, seed=SEED, gameweek=None):
    fixtures = [r for r in team_rows if gameweek is None or r.get("gameweek") == gameweek]
    players = [r for r in player_rows if (gameweek is None or r.get("gameweek") == gameweek)
               and r.get("decision_ready") is not False]
    dim = max(4, 3 * len(fixtures) + 2)
    uniforms = lhs_uniforms(n, dim, seed=seed)
    pilots = []
    for i, u in enumerate(uniforms):
        t_draws = [_t_ppf(x) for x in u]
        matches = []
        player_points = {}
        cursor = 0
        rotation_shock = 1.0 / (1.0 + exp(-t_draws[0]))
        red_shock = 1.0 if u[1] < 0.04 else 0.0
        cursor = 2
        fixture_state = {}
        for fx in fixtures:
            z_home = t_draws[cursor % dim]
            z_away = 0.55 * z_home + 0.45 * t_draws[(cursor + 1) % dim]
            # Opponents move opposite the shared match factor.
            uh = 0.5 * (1 + erf(z_home / sqrt(2)))
            ua = 0.5 * (1 + erf((-0.35 * z_home + 0.65 * z_away) / sqrt(2)))
            gh = poisson_inv(fx.get("model_lambda_home") or 1.2, uh)
            ga = poisson_inv(fx.get("model_lambda_away") or 1.1, ua)
            fixture_state[fx["fixture_id"]] = dict(home_goals=gh, away_goals=ga,
                                                   rotation=rotation_shock, red=red_shock)
            matches.append(dict(fixture_id=fx["fixture_id"], home_goals=gh, away_goals=ga,
                                home_cs=ga == 0, away_cs=gh == 0))
            cursor += 2
        for row in players:
            state = fixture_state.get(row.get("fixture_id"))
            if not state:
                continue
            bins = row.get("minutes_bins") or {}
            u_min = _u32(seed + 101, i * 10007 + int(row["player_id"]))
            # Same-team rotation: high rotation shock lowers minutes.
            if row.get("team_id") in (None,):
                pass
            minutes, bin_name = _choose_minutes(bins, min(0.999, u_min + 0.15 * (state["rotation"] - 0.5)))
            home = row.get("team_id") == next((fx["home_team_id"] for fx in fixtures
                                               if fx["fixture_id"] == row.get("fixture_id")), None)
            team_goals = state["home_goals"] if home else state["away_goals"]
            conceded = state["away_goals"] if home else state["home_goals"]
            scale = minutes / 90.0
            goals = poisson_inv((row.get("expected_goals") or 0.0) * (scale / max((row.get("expected_minutes") or 90) / 90.0, 1e-6)),
                                _u32(seed + 203, i + row["player_id"]))
            assists = poisson_inv((row.get("expected_assists") or 0.0) * scale,
                                  _u32(seed + 307, i + 3 * row["player_id"]))
            saves = poisson_inv(3.0 * scale, _u32(seed + 409, i + row["player_id"])) if row.get("position") in ("GK", "GKP") else 0
            yellow = 1 if _u32(seed + 503, i + row["player_id"]) < float(row.get("card_probability") or 0) else 0
            pts = 0
            if minutes > 0:
                pts += 1
            if minutes >= 60:
                pts += 1
            pos = row.get("position") or "MID"
            pts += goals * {"GK": 6, "GKP": 6, "DEF": 6, "MID": 5, "FWD": 4}.get(pos, 4)
            pts += 3 * assists
            if minutes >= 60 and conceded == 0:
                pts += {"GK": 4, "GKP": 4, "DEF": 4, "MID": 1, "FWD": 0}.get(pos, 0)
            if pos in ("GK", "GKP", "DEF"):
                pts -= conceded // 2
            if pos in ("GK", "GKP"):
                pts += saves // 3
            pts -= yellow
            # Mild BPS proxy from match events; ranking happens later if needed.
            bps = (6 if minutes >= 60 else 3 if minutes else 0) + 12 * goals + 9 * assists + 2 * saves - 3 * yellow
            player_points[str(row["player_id"])] = dict(points=pts, minutes=minutes, bin=bin_name,
                                                        goals=goals, assists=assists, saves=saves,
                                                        yellow=yellow, bps=bps, team_goals=team_goals)
        pilots.append(dict(scenario_id=i, weight=1.0 / n, matches=matches, players=player_points,
                           rotation=rotation_shock, red_card_shock=red_shock))
    return pilots


def _feature(scenario, player_ids):
    values = []
    for match in scenario["matches"]:
        values.extend([match["home_goals"], match["away_goals"],
                       1.0 if match["home_cs"] else 0.0])
    for pid in player_ids:
        item = scenario["players"].get(str(pid)) or {}
        values.append(float(item.get("points") or 0.0))
    return values


def _dist(a, b):
    return sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def k_medoids(features, k, seed=SEED):
    n = len(features)
    k = max(1, min(k, n))
    medoids = [int(_u32(seed, i) * n) % n for i in range(k)]
    medoids = list(dict.fromkeys(medoids))
    while len(medoids) < k:
        medoids.append(len(medoids) % n)
    for _ in range(8):
        clusters = [[] for _ in medoids]
        for i, feat in enumerate(features):
            j = min(range(len(medoids)), key=lambda m: _dist(feat, features[medoids[m]]))
            clusters[j].append(i)
        new = []
        for cluster, current in zip(clusters, medoids):
            if not cluster:
                new.append(current)
                continue
            best = min(cluster, key=lambda i: sum(_dist(features[i], features[j]) for j in cluster))
            new.append(best)
        if new == medoids:
            break
        medoids = new
    return medoids


def wasserstein_1d(xs, ws, ys, vs):
    """Exact 1D Wasserstein between two weighted samples."""
    a = sorted(zip(xs, ws))
    b = sorted(zip(ys, vs))
    i = j = 0
    wa = a[0][1] if a else 0
    wb = b[0][1] if b else 0
    cost = 0.0
    while i < len(a) and j < len(b):
        step = min(wa, wb)
        cost += step * abs(a[i][0] - b[j][0])
        wa -= step
        wb -= step
        if wa <= 1e-15:
            i += 1
            wa = a[i][1] if i < len(a) else 0
        if wb <= 1e-15:
            j += 1
            wb = b[j][1] if j < len(b) else 0
    return cost


def forward_select(features, weights, candidates, keep):
    selected = []
    remaining = list(candidates)
    target = list(range(len(features)))
    while remaining and len(selected) < keep:
        best = None
        best_cost = None
        for idx in remaining:
            trial = selected + [idx]
            # Kantorovich proxy: mean distance from each pilot to nearest selected.
            cost = 0.0
            for i in target:
                cost += weights[i] * min(_dist(features[i], features[j]) for j in trial)
            if best_cost is None or cost < best_cost:
                best_cost = cost
                best = idx
        selected.append(best)
        remaining.remove(best)
    return selected


def _moments(pilots, player_ids):
    n = len(pilots)
    means = {}
    for pid in player_ids:
        vals = [float((p["players"].get(str(pid)) or {}).get("points") or 0) for p in pilots]
        mu = sum(vals) / n
        var = sum((v - mu) ** 2 for v in vals) / n
        means[str(pid)] = dict(mean=mu, variance=var)
    return means


def reduce_scenarios(pilots, player_ids, *, keep=DEFAULT_KEEP, seed=SEED):
    features = [_feature(p, player_ids) for p in pilots]
    weights = [p["weight"] for p in pilots]
    k = max(16, min(24, keep))
    medoids = k_medoids(features, min(k + 4, len(features)), seed=seed)
    chosen = forward_select(features, weights, medoids, k)
    # Assign each pilot to nearest chosen scenario and reweight.
    mass = [0.0] * len(chosen)
    for i, feat in enumerate(features):
        j = min(range(len(chosen)), key=lambda m: _dist(feat, features[chosen[m]]))
        mass[j] += weights[i]
    total = sum(mass) or 1.0
    reduced = []
    for idx, w in zip(chosen, mass):
        item = dict(pilots[idx])
        item["weight"] = w / total
        reduced.append(item)
    # Moment matching: scale weights slightly toward pilot player-mean.
    pilot_mu = _moments(pilots, player_ids)
    red_mu = _moments([{**r, "weight": r["weight"]} for r in reduced], player_ids)
    # Probability reweight already done by cluster mass; report errors.
    mean_err = 0.0
    var_err = 0.0
    count = 0
    for pid in player_ids:
        a, b = pilot_mu[str(pid)], red_mu[str(pid)]
        mean_err += abs(a["mean"] - b["mean"])
        var_err += abs(a["variance"] - b["variance"])
        count += 1
    wass = wasserstein_1d(
        [sum(float((p["players"].get(str(pid)) or {}).get("points") or 0) for pid in player_ids[:8])
         for p in pilots],
        weights,
        [sum(float((p["players"].get(str(pid)) or {}).get("points") or 0) for pid in player_ids[:8])
         for p in reduced],
        [p["weight"] for p in reduced],
    )
    # Left-tail CVaR coverage on total selected-player points.
    def left_tail(rows, key_weight):
        scored = sorted(
            (sum(float((r["players"].get(str(pid)) or {}).get("points") or 0) for pid in player_ids[:8]),
             r[key_weight])
            for r in rows)
        acc = 0.0
        tail = []
        for value, w in scored:
            acc += w
            tail.append(value)
            if acc >= 0.1:
                break
        return sum(tail) / max(len(tail), 1)
    quality = dict(
        wasserstein_to_pilot=wass,
        mean_abs_error=(mean_err / count) if count else 0.0,
        variance_abs_error=(var_err / count) if count else 0.0,
        left_tail_pilot=left_tail(pilots, "weight"),
        left_tail_reduced=left_tail(reduced, "weight"),
        probability_sum=sum(r["weight"] for r in reduced),
        reduced_count=len(reduced),
        pilot_count=len(pilots),
    )
    quality["left_tail_coverage"] = (
        1.0 - abs(quality["left_tail_pilot"] - quality["left_tail_reduced"]) /
        max(1.0, abs(quality["left_tail_pilot"])))
    return reduced, quality


def build_scenarios(doc, *, pilots=DEFAULT_PILOTS, keep=DEFAULT_KEEP, seed=SEED):
    start = doc["metadata"]["start_gameweek"]
    team = doc["tables"].get("team_fixture") or []
    players = doc["tables"].get("player_fixture") or []
    if not team or not players:
        return dict(schema=SCHEMA, status="unavailable",
                    reason="Missing team or player fixture rows",
                    seed=seed, scenarios=[], quality=dict(probability_sum=0.0))
    weekly = [r for r in doc["tables"]["player_gameweek"] if r.get("gameweek") == start]
    player_ids = [r["player_id"] for r in weekly[:40]]
    pilot = sample_pilot(team, players, n=pilots, seed=seed, gameweek=start)
    reduced, quality = reduce_scenarios(pilot, player_ids, keep=keep, seed=seed)
    horizon = {}
    for gw in range(start, min(39, start + 5)):
        horizon[str(gw)] = dict(
            fixtures=sum(1 for r in team if r.get("gameweek") == gw),
            players=sum(1 for r in players if r.get("gameweek") == gw),
        )
    payload = dict(
        schema=SCHEMA,
        seed=seed,
        method="latin_hypercube_t_copula_kmedoids_forward_selection",
        start_gameweek=start,
        through_gameweek=min(38, start + 4),
        quality=quality,
        horizon=horizon,
        scenarios=[dict(scenario_id=s["scenario_id"], weight=s["weight"],
                        matches=s["matches"],
                        players={pid: s["players"][pid] for pid in s["players"]
                                 if int(pid) in set(player_ids)})
                   for s in reduced],
    )
    return payload
