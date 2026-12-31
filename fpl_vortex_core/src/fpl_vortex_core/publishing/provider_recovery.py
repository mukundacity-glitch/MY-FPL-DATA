"""One bounded recapture for a known late provider ledger, not a model change."""
from ..ingestion.provider_history import ProviderLedgerPending, pending_history


def collect_training_inputs(core_root, *, capture, compute, expected_target=None):
    capture_flags = dict(include_recent_minutes=True, include_bps_history=True,
                         include_phase10_availability=True, include_raw_observations=True,
                         allow_pending_history=True)
    def read(src):
        if not src["history_gws"]:
            raise ValueError("No verified settled history available for the selected model")
        return compute(core_root, players=src["rows"], fixtures=src["settled_fixtures"],
                       season=src["day3_bps"]["season"], cutoff=src["cutoff"],
                       settled_gameweeks=src["history_gws"], include_observations=True)

    src = capture(**capture_flags)
    if expected_target is not None and src["target_gw"] != expected_target:
        raise ValueError("Requested target does not match the upcoming official gameweek")
    try:
        _, observations = read(src)
    except ProviderLedgerPending as failure:
        target = src["target_gw"]
        # The original capture is fully reconciled. Recovery is safe only for
        # the immediately preceding whole GW, with all older GWs present.
        pending_history(src["history_gws"], src["excluded_history_gameweeks"],
                        target, failure.gameweek)
        if not failure.missing or not set(failure.missing) <= {"player_match", "shots"}:
            raise ValueError("Invalid provider recovery reason") from failure
        print(str(failure) + "; recapturing with the latest GW explicitly excluded", flush=True)
        previous = src
        src = capture(**capture_flags, provider_pending_gameweek=failure.gameweek)
        if (src["target_gw"] != target or src["deadline"] != previous["deadline"]
                or src["day3_bps"]["season"] != previous["day3_bps"]["season"]
                or src["history_gws"] != list(range(1, failure.gameweek))
                or src["excluded_history_gameweeks"] != [failure.gameweek]):
            raise ValueError("Official history changed during provider recovery") from failure
        # Do not catch subsequent failures: no additional excluded GWs, no
        # retries of invalid identity/schema data, no zero-filled statistics.
        _, observations = read(src)
        src["provider_history_pending"] = dict(gameweek=failure.gameweek,
            match_id=failure.match_id, missing=list(failure.missing),
            policy="defer_single_latest_gameweek")
    return src, observations
