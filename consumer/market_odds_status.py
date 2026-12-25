"""Report market-odds availability without fabricating a live feed."""
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "fpl_vortex_core" / "src"))
from fpl_vortex_core.team_math.odds_ingest import find_snapshot, load_validated_markets  # noqa: E402


def build_status(root=ROOT, *, now=None):
    root = Path(root)
    now = now or datetime.now(timezone.utc)
    catalog = {
        "market_comparison": root / "exports/market_comparison/latest.json",
        "market_evidence": root / "exports/market_evidence/latest.json",
        "season_market_comparison": root / "exports/season_market_comparison/latest.json",
    }
    files = {}
    for name, path in catalog.items():
        files[name] = dict(present=path.is_file(), path=str(path.relative_to(root)) if path.is_file() else None)
    observations = sorted((root / "historical_data/market_odds/observations").glob("*.json")) if (
        root / "historical_data/market_odds/observations").is_dir() else []
    live = root / "exports/metrics_current/current-predictions.json.gz"
    ingest = load_validated_markets(root)
    snapshot = find_snapshot(root)
    blend = ingest["market_odds_status"]
    return dict(
        checked_at=now.isoformat(),
        live_forecast_blend=blend,
        market_odds_status=blend,
        live_forecast_reason=ingest.get("reason"),
        consumer_contract="validated_snapshot_or_explicit_unused",
        catalog_files_on_this_branch=files,
        observation_receipts_on_this_branch=len(observations),
        catalog_branch="master-engine/phase-1-scaffold",
        catalog_note=("Published comparison and evidence files live on the catalog branch, not on main. "
                      "They are comparison products and are not blended into live xPts."),
        original_analytics_odds_api="optional_ODDS_API_KEY_benchmark_only",
        odds_api_key_present=bool(os.environ.get("ODDS_API_KEY", "").strip()),
        validated_snapshot_present=snapshot is not None,
        validated_snapshot_path=None if snapshot is None else str(snapshot.relative_to(root)),
        silent_fallback_allowed=False,
        live_metrics_present=live.is_file(),
    )


if __name__ == "__main__":
    status = build_status()
    out = ROOT / "reports/market_odds_status.json"
    out.write_text(json.dumps(status, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(out.read_text(encoding="utf-8"))
