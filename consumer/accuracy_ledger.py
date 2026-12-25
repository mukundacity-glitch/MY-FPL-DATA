"""Score saved pre-deadline forecasts against results and a simple baseline, per Gameweek."""
import gzip
import json
import math
from pathlib import Path

BUCKETS = ((0, 1), (1, 30), (30, 60), (60, 75), (75, 91))


def mean(values):
    values = list(values)
    return round(math.fsum(values) / len(values), 4) if values else None


def load(path):
    return json.loads(gzip.decompress(path.read_bytes()))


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
        for r in load(saved)["payload"]["players"]:
            pid = r["player_id"]
            if r["gameweek"] != gw or pid not in actual or pid not in code or r["analytical_xpts"] is None:
                continue
            # Baseline: season average from earlier Gameweeks only.
            past = [x["total_points"] for x in history.get((season, code[pid]), []) if x["gameweek"] < gw]
            rows.append((r["position"], r["analytical_xpts"], r["expected_minutes"], mean(past) or 0.0,
                         actual[pid]["total_points"], actual[pid]["minutes"]))
        if rows:
            weeks[f"{season} GW{gw:02d}"] = score(rows)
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
