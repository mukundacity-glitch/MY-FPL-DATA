"""Explicit model identity selection for verified local forecast editions."""
from collections.abc import Mapping


MODEL_ROLES = frozenset({
    "scoring", "player_forecast", "team_goals", "team_probabilities",
    "team_fdr", "free_hit",
})


def require_models(receipt, expected_models):
    """Match exact component IDs after the existing edition validator succeeds.

    This does not validate a receipt, discover editions, or promote models.
    """
    if not isinstance(expected_models, Mapping) or not expected_models:
        raise ValueError("Explicit model selection is required")
    actual = receipt.get("selected_math")
    if not isinstance(actual, Mapping):
        raise ValueError("Missing verified model identities")
    for role, model_id in expected_models.items():
        if role not in MODEL_ROLES:
            raise ValueError("Unknown forecast component")
        if not isinstance(model_id, str) or not model_id or model_id.strip() != model_id:
            raise ValueError("Exact model ID is required")
        if actual.get(role) != model_id:
            raise ValueError(f"Requested model unavailable for {role}")
    return receipt


def validate_model_edition(directory, *, expected_models, season, gameweek,
                           deadline, now=None):
    """Use the established live-edition validator, then match requested models.

    A validated draft remains a draft. This API does not authorize downstream
    use, execute forecasts, or convert archived data to a live edition.
    """
    from .verify_forecast import validate

    if not season or type(gameweek) is not int or not 1 <= gameweek <= 38 or deadline is None:
        raise ValueError("Explicit season, gameweek and deadline are required")
    receipt = validate(directory, now=now, season=season, gameweek=gameweek,
                       deadline=deadline, allow_retain=True)
    return require_models(receipt, expected_models)
