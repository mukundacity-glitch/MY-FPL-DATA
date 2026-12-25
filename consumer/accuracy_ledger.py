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
        actual = {p["player_id"]: p for p in load(path)["payload"]["players"]}
        rows = []
        bin_pairs = []
        for r in load(saved)["payload"]["players"]:
            pid = r["player_id"]
            if r["gameweek"] != gw or pid not in actual or pid not in code or r["analytical_xpts"] is None:
                continue
            # Baseline: season average from earlier Gameweeks only.
            past = [x["total_points"] for x in history.get((season, code[pid]), []) if x["gameweek"] < gw]
            rows.append((r["position"], r["analytical_xpts"], r["expected_minutes"], mean(past) or 0.0,
                         actual[pid]["total_points"], actual[pid]["minutes"]))
            bins = predicted_bins(r)
            if bins is not None:
                bin_pairs.append((bins, actual[pid]["minutes"]))
        if rows:
            scored = score(rows)
            scored["minutes_bins"] = score_minutes_bins(bin_pairs)
            weeks[f"{season} GW{gw:02d}"] = scored
    try:
        from calibration import calibration_status
    except ImportError:
        from consumer.calibration import calibration_status
    weeks["calibration"] = calibration_status({k: v for k, v in weeks.items() if k != "calibration"})
    return weeks


if __name__ == "__main__":
    base = Path(__file__).resolve().parents[1]
    out = base / "reports/accuracy_ledger.json"
    out.write_text(json.dumps(run(base), indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(out.read_text(encoding="utf-8"))
