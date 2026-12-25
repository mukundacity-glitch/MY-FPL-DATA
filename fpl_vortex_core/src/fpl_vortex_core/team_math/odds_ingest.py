"""Load a validated bookmaker snapshot for the live team-lambda blend.

Odds are never fabricated. A missing snapshot with no ``ODDS_API_KEY`` is
reported as ``NO_ODDS_API_KEY``. A present key without a validated snapshot
leaves the blend unused.
"""
from math import isfinite
from pathlib import Path
import json
import os

SNAPSHOT_CANDIDATES = (
    "data/market_odds/validated_snapshot.json",
    "exports/market_odds/validated_snapshot.json",
)
BLEND_WEIGHT = 0.35


def _finite(value):
    return type(value) in (int, float) and isfinite(value)


def find_snapshot(root):
    root = Path(root)
    for relative in SNAPSHOT_CANDIDATES:
        path = root / relative
        if path.is_file():
            return path
    return None


def validate_snapshot(doc):
    if not isinstance(doc, dict):
        raise ValueError("Odds snapshot must be an object")
    fixtures = doc.get("fixtures")
    if not isinstance(fixtures, list) or not fixtures:
        raise ValueError("Odds snapshot has no fixtures")
    markets = {}
    for row in fixtures:
        if not isinstance(row, dict) or type(row.get("fixture_id")) is not int:
            raise ValueError("Odds snapshot fixture identity")
        home, away = row.get("implied_lambda_home"), row.get("implied_lambda_away")
        if not _finite(home) or not _finite(away) or home < 0 or away < 0:
            raise ValueError("Invalid market-implied team rates")
        markets[int(row["fixture_id"])] = dict(
            implied_lambda_home=float(home), implied_lambda_away=float(away),
            provider=row.get("provider") or doc.get("provider"),
            observed_at=row.get("observed_at") or doc.get("observed_at"))
    return markets


def load_validated_markets(root):
    path = find_snapshot(root)
    key_present = bool(os.environ.get("ODDS_API_KEY", "").strip())
    if path is None:
        status = "not_used" if key_present else "NO_ODDS_API_KEY"
        reason = ("ODDS_API_KEY is present but no validated snapshot file is on disk"
                  if key_present else
                  "No validated odds snapshot and ODDS_API_KEY is missing")
        return dict(markets=None, weight=0.0, market_odds_status=status,
                    reason=reason, snapshot_path=None, key_present=key_present)
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        markets = validate_snapshot(doc)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        return dict(markets=None, weight=0.0, market_odds_status="not_used",
                    reason=f"Snapshot rejected: {exc}", snapshot_path=str(path),
                    key_present=key_present)
    return dict(markets=markets, weight=BLEND_WEIGHT, market_odds_status="blended",
                reason="Validated bookmaker snapshot blended into team lambdas",
                snapshot_path=str(path), key_present=key_present,
                fixture_count=len(markets))
