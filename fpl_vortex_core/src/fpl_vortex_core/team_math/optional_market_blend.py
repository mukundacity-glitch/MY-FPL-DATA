"""Optional bookmaker blend for team goal rates.

The live forecast stays deterministic and offline by default. A caller may
supply already-validated market probabilities; this module never fetches odds.
If no market snapshot is supplied, team rows are returned unchanged.
"""
from math import isfinite


def _finite(value):
    return type(value) in (int, float) and isfinite(value)


def blend_team_fixture(row, market=None, *, weight=0.0):
    """Blend model lambdas toward market-implied totals when a snapshot exists."""
    result = dict(row)
    result["market_odds_status"] = "not_used"
    if not market or weight <= 0:
        return result
    if not 0 < weight <= 0.5:
        raise ValueError("Market blend weight must be in (0, 0.5]")
    home = market.get("implied_lambda_home")
    away = market.get("implied_lambda_away")
    if not _finite(home) or not _finite(away) or home < 0 or away < 0:
        raise ValueError("Invalid market-implied team rates")
    if not _finite(row.get("model_lambda_home")) or not _finite(row.get("model_lambda_away")):
        raise ValueError("Missing model team rates")
    result["model_lambda_home"] = (1 - weight) * float(row["model_lambda_home"]) + weight * float(home)
    result["model_lambda_away"] = (1 - weight) * float(row["model_lambda_away"]) + weight * float(away)
    result["market_odds_status"] = "optional_blend"
    result["market_blend_weight"] = weight
    return result


def maybe_blend_team_table(rows, markets=None, *, weight=0.0):
    markets = markets or {}
    blended = [blend_team_fixture(row, markets.get(row.get("fixture_id")), weight=weight)
               for row in rows]
    used = any(row["market_odds_status"] == "optional_blend" for row in blended)
    return blended, dict(market_odds_status="optional_blend" if used else "not_used",
                         fixtures=len(blended), weight=weight if used else 0.0)
