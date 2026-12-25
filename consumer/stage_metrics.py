"""Stage a decision-free, versioned input edition from one verified capture."""
import gzip
import hashlib
import json
from pathlib import Path
import sys

try:
    from .verify_forecast import read_metrics
except ImportError:
    from verify_forecast import read_metrics


def stage(source, target):
    receipt, doc = read_metrics(source)
    meta = doc["metadata"]
    start = meta["start_gameweek"]
    history = meta["settled_history_gameweeks"]
    if not history or sorted(set(history)) != sorted(history) or not all(1 <= g < start for g in history):
        raise ValueError("Invalid settled history")
    raw = (source / "current-predictions.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != receipt["forecast_sha256"] or json.loads(raw).get("decisions"):
        raise ValueError("Expected the original metrics-only capture")
    target.mkdir(parents=True, exist_ok=True)
    (target / "current-predictions.json.gz").write_bytes(gzip.compress(raw, mtime=0))
    (target / "receipt.json").write_bytes((source / "receipt.json").read_bytes())
    players = []
    codes = {p["player_id"]: p["player_code"] for p in doc["roster"]}
    for row in doc["tables"]["player_gameweek"]:
        if row["gameweek"] != start:
            continue
        mins = row["expected_minutes"]
        points = row["analytical_xpts"]
        rate = points / mins if row["coverage"] == "complete" and mins else None
        players.append(dict(row, player_code=codes[row["player_id"]], xpts_per_minute=rate))
    keys = ("fixture_id","gameweek","home_team_id","away_team_id","kickoff_time",
            "model_lambda_home","model_lambda_away","home_clean_sheet_probability",
            "away_clean_sheet_probability","overall_fdr_home","overall_fdr_away")
    fixtures = [{k: r[k] for k in keys} for r in doc["tables"]["team_fixture"]]
    payload = dict(version=1, status="provisional", receipt=receipt, settled=history,
                   players=players, fixtures=fixtures)
    (target / "planning.json").write_text(json.dumps(payload, allow_nan=False, separators=(",",":")))
    scenarios = source / "scenarios.json"
    if scenarios.is_file():
        payload_scenarios = json.loads(scenarios.read_bytes())
        if not isinstance(payload_scenarios, dict) or payload_scenarios.get("schema") != "fpl_data_scenarios_v1":
            raise ValueError("scenarios.json is present but not a verified FPL Data scenarios edition")
        (target / "scenarios.json").write_bytes(scenarios.read_bytes())


if __name__ == "__main__":
    stage(Path(sys.argv[1]), Path(sys.argv[2]))
