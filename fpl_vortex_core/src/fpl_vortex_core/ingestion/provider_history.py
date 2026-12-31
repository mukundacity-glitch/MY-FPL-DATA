"""Narrow incomplete-provider recovery policy; never fill missing statistics."""

class ProviderLedgerPending(ValueError):
    """A reconciled provider fixture has no raw player or shot ledger."""
    def __init__(self, gameweek, match_id, missing):
        self.gameweek = gameweek
        self.match_id = match_id
        self.missing = tuple(missing)
        super().__init__(f"GW{gameweek} provider ledger pending: {match_id} ({', '.join(missing)})")


def require_ledger(gameweek, match_id, raw_match_rows, mapped_match_rows, shot_rows):
    # Existing rows with no usable ID mapping indicate a schema/identity
    # defect, not a late ledger. Never downgrade that to incomplete history.
    if raw_match_rows and not mapped_match_rows:
        raise ValueError(f"Provider player identities unavailable: {match_id}")
    missing = []
    if not raw_match_rows:
        missing.append("player_match")
    if not shot_rows:
        missing.append("shots")
    if missing:
        raise ProviderLedgerPending(gameweek, match_id, missing)


def pending_history(completed, official_pending, target, provider_deferred):
    """Allow exactly the immediately preceding complete GW to be deferred."""
    pending = set(official_pending)
    if provider_deferred is None:
        return pending
    if (type(provider_deferred) is not int or target < 3
            or provider_deferred != target - 1 or pending
            or set(completed) != set(range(1, target))):
        raise ValueError("Provider recovery requires one latest complete gameweek and contiguous earlier history")
    return {provider_deferred}
