"""Score saved pre-deadline forecasts against results and a simple baseline, per Gameweek."""
import gzip
import json
import math
from pathlib import Path

BUCKETS = ((0, 1), (1, 30), (30, 60), (60, 75), (75, 91))
MINUTE_BINS = ("0", "1-59", "60-89", "90")
LOG_EPS = 1e-15


def mean(values):
    values = list(values)
    return round(math.fsum(values) / len(values), 4) if values else None


def load(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def actual_minutes_bin(minutes):
    minutes = int(minutes)
    if minutes <= 0:
        return "0"
    if minutes < 60:
        return "1-59"
    if minutes < 90:
        return "60-89"
    return "90"


def predicted_bins(row):
    bins = row.get("minutes_bins")
    if isinstance(bins, dict) and all(k in bins and type(bins[k]) in (int, float) for k in MINUTE_BINS):
        values = {k: max(0.0, float(bins[k])) for k in MINUTE_BINS}
        total = sum(values.values())
        if total <= 0:
            return None
        return {k: values[k] / total for k in MINUTE_BINS}
    keys = (("p_min_0", "0"), ("p_min_1_59", "1-59"), ("p_min_60_89", "60-89"), ("p_min_90", "90"))
    if all(type(row.get(src)) in (int, float) for src, _ in keys):
        values = {dest: max(0.0, float(row[src])) for src, dest in keys}
        total = sum(values.values())
        if total <= 0:
            return None
        return {k: values[k] / total for k in MINUTE_BINS}
    return None


def score_minutes_bins(pairs):
    """pairs: (predicted_bins, actual_minutes)."""
    if not pairs:
        return dict(status="unavailable", reason="No archived 4-bin minutes forecasts for this week",
                    players=0, brier=None, log_loss=None, per_bin={})
    brier = []
    log_loss = []
    per_bin = {k: [] for k in MINUTE_BINS}
    for bins, minutes in pairs:
        actual = actual_minutes_bin(minutes)
        brier.append(sum((bins[k] - (1.0 if k == actual else 0.0)) ** 2 for k in MINUTE_BINS))
        log_loss.append(-math.log(max(LOG_EPS, bins[actual])))
        for k in MINUTE_BINS:
            per_bin[k].append((bins[k] - (1.0 if k == actual else 0.0)) ** 2)
    return dict(
        status="scored",
        players=len(pairs),
        brier=mean(brier),
        log_loss=mean(log_loss),
        per_bin={k: {"brier": mean(per_bin[k]),
                     "mean_predicted": mean(bins[k] for bins, _ in pairs),
                     "actual_rate": mean(1.0 if actual_minutes_bin(m) == k else 0.0
                                         for _, m in pairs)}
                 for k in MINUTE_BINS},
    )


def crps_normal(mean_points, std_points, actual):
    """CRPS of a Normal forecast; used when a full PMF is not archived."""
    if std_points is None or std_points <= 1e-9:
        return abs(float(mean_points) - float(actual))
    z = (float(actual) - float(mean_points)) / float(std_points)
    # Closed form for N(mu, sigma^2).
    phi = math.exp(-0.5 * z * z) / math.sqrt(2 * math.pi)
    cdf = 0.5 * (1.0 + math.erf(z / math.sqrt(2)))
    return float(std_points) * (z * (2 * cdf - 1) + 2 * phi - 1 / math.sqrt(math.pi))


def score_crps(pairs):
    """pairs: (mean, std, actual_points)."""
    if not pairs:
        return dict(status="unavailable", reason="No archived point distributions for this week",
                    players=0, crps=None)
    values = [crps_normal(mu, sd, actual) for mu, sd, actual in pairs]
    return dict(status="scored", players=len(values), crps=mean(values),
                method="normal_approx_from_archived_mean_std")


def score_team_markets(forecast_fixtures, actual_fixtures):
    if not forecast_fixtures or not actual_fixtures:
        return dict(status="unavailable", reason="Missing archived team forecasts or settled scores",
                    fixtures=0, goal_log_loss=None, clean_sheet_log_loss=None)
    actual = {row.get("id", row.get("fixture_id")): row for row in actual_fixtures}
    goal_ll = []
    cs_ll = []
    for row in forecast_fixtures:
        fid = row.get("fixture_id")
        obs = actual.get(fid)
        if not obs:
            continue
        hg, ag = obs.get("team_h_score"), obs.get("team_a_score")
        if type(hg) is not int or type(ag) is not int:
            continue
        lam_h = row.get("model_lambda_home")
        lam_a = row.get("model_lambda_away")
        if type(lam_h) in (int, float) and type(lam_a) in (int, float) and lam_h > 0 and lam_a > 0:
            # Independent Poisson log-loss on the settled scoreline.
            def pois(k, lam):
                return math.exp(-lam) * lam ** k / math.factorial(k)
            p = max(LOG_EPS, pois(hg, lam_h) * pois(ag, lam_a))
            goal_ll.append(-math.log(p))
        home_cs = row.get("home_clean_sheet_probability")
        away_cs = row.get("away_clean_sheet_probability")
        if type(home_cs) in (int, float):
            y = 1.0 if ag == 0 else 0.0
            p = min(1 - LOG_EPS, max(LOG_EPS, float(home_cs)))
            cs_ll.append(-(y * math.log(p) + (1 - y) * math.log(1 - p)))
        if type(away_cs) in (int, float):
            y = 1.0 if hg == 0 else 0.0
            p = min(1 - LOG_EPS, max(LOG_EPS, float(away_cs)))
            cs_ll.append(-(y * math.log(p) + (1 - y) * math.log(1 - p)))
    if not goal_ll and not cs_ll:
        return dict(status="unavailable", reason="Archived team rows lack lambdas or clean-sheet probabilities",
                    fixtures=0, goal_log_loss=None, clean_sheet_log_loss=None)
    return dict(status="scored", fixtures=len(goal_ll),
                goal_log_loss=mean(goal_ll), clean_sheet_log_loss=mean(cs_ll))


def score(rows):
    """rows: (position, predicted_points, predicted_minutes, baseline_points, points, minutes)."""
    top = lambda i: mean(r[4] for r in sorted(rows, key=lambda r: -r[i])[:20])
    return {
        "players": len(rows),
        "points_mae": mean(abs(r[1] - r[4]) for r in rows),
        "baseline_points_mae": mean(abs(r[3] - r[4]) for r in rows),
        "minutes_mae": mean(abs(r[2] - r[5]) for r in rows),
        "top20_actual": top(1),
        "baseline_top20_actual": top(3),
        "position_bias": {p: mean(r[1] - r[4] for r in rows if r[0] == p and r[2] > 0)
                          for p in sorted({r[0] for r in rows})},
        "minute_buckets": {f"{lo}-{hi}": {"predicted": mean(r[2] for r in rows if lo <= r[2] < hi),
                                          "actual": mean(r[5] for r in rows if lo <= r[2] < hi)}
                           for lo, hi in BUCKETS},
    }


def rotation_errors(pairs):
    """Report expected-minute errors by pre-match workload without changing forecasts."""
    result = {}
    for row, actual in pairs:
        minutes = row.get("expected_minutes")
        if not all(type(x) in (int, float) and math.isfinite(x) for x in (minutes, actual)):
            continue
        flags = set(row.get("congestion_flags") or [])
        if flags.intersection({"ucl_midweek", "europa_midweek", "conference_midweek", "fa_cup", "efl_cup"}):
            group = "cup_or_europe"
        elif flags.intersection({"short_rest", "tight_rest"}):
            group = "short_rest"
        elif not flags or flags.intersection({"external_schedule_empty", "external_schedule_unavailable"}):
            group = "unknown_schedule"
        else:
            group = "other"
        result.setdefault(group, []).append(minutes - actual)
    return {key: dict(players=len(errors), mae=mean(abs(x) for x in errors), bias=mean(errors))
            for key, errors in result.items()}


def run(root):
    root = Path(root)
    current = load(root / "exports/metrics_current/current-predictions.json.gz")
    code = {p["player_id"]: p["player_code"] for p in current["roster"]}
    history = {}
    for r in current["player_history"]:
        history.setdefault((r["season_label"], r["player_code"]), []).append(r)
    weeks = {}
    for path in sorted((root / "forecast_archive/settlements").glob("*/gw*.json.gz")):
        season, gw = path.parent.name, int(path.name.split(".")[0][2:])
        saved = root / "forecast_archive/selected" / season / path.name
        if not saved.exists():
            continue
        settlement = load(path)["payload"]
        actual = {p["player_id"]: p for p in settlement["players"]}
        saved_payload = load(saved)["payload"]
        rows = []
        bin_pairs = []
        rotation_pairs = []
        crps_pairs = []
        for r in saved_payload["players"]:
            pid = r["player_id"]
            if r["gameweek"] != gw or pid not in actual or pid not in code or r["analytical_xpts"] is None:
                continue
            # Baseline: season average from earlier Gameweeks only.
            past = [x["total_points"] for x in history.get((season, code[pid]), []) if x["gameweek"] < gw]
            rows.append((r["position"], r["analytical_xpts"], r["expected_minutes"], mean(past) or 0.0,
                         actual[pid]["total_points"], actual[pid]["minutes"]))
            rotation_pairs.append((r, actual[pid]["minutes"]))
            bins = predicted_bins(r)
            if bins is not None:
                bin_pairs.append((bins, actual[pid]["minutes"]))
            mu = r.get("points_mean", r.get("analytical_xpts"))
            sd = r.get("points_std")
            if type(mu) in (int, float) and type(sd) in (int, float):
                crps_pairs.append((mu, sd, actual[pid]["total_points"]))
        if rows:
            scored = score(rows)
            scored["minutes_bins"] = score_minutes_bins(bin_pairs)
            scored["rotation_minutes"] = rotation_errors(rotation_pairs)
            scored["crps"] = score_crps(crps_pairs)
            scored["team_markets"] = score_team_markets(
                saved_payload.get("fixtures") or [], settlement.get("fixtures") or [])
            weeks[f"{season} GW{gw:02d}"] = scored
    try:
        from .calibration import calibration_status
    except ImportError:
        from calibration import calibration_status
    weeks["calibration"] = calibration_status({k: v for k, v in weeks.items() if k != "calibration"})
    return weeks


if __name__ == "__main__":
    base = Path(__file__).resolve().parents[1]
    out = base / "reports/accuracy_ledger.json"
    out.write_text(json.dumps(run(base), indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(out.read_text(encoding="utf-8"))
