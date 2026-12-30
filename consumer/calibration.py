"""Hold-out calibration hook. Corrections stay off until 6+ Gameweeks are scored."""
MIN_SCORED_GAMEWEEKS = 6


def scored_gameweeks(ledger):
    return sorted(ledger)


def calibration_status(ledger):
    weeks = scored_gameweeks(ledger)
    ready = len(weeks) >= MIN_SCORED_GAMEWEEKS
    return {
        "scored_gameweeks": weeks,
        "scored_count": len(weeks),
        "minimum_required": MIN_SCORED_GAMEWEEKS,
        "ready": ready,
        "apply_corrections": False,
        "reason": ("Need 6+ scored Gameweeks and a hold-out week before any position or minutes correction."
                   if not ready else
                   "Enough weeks exist to trial a correction on a week that was not used for fitting; do not apply automatically."),
        "holdout_policy": "fit_on_earlier_weeks_score_on_later_unseen_week",
    }


def propose_corrections(ledger):
    status = calibration_status(ledger)
    if not status["ready"]:
        return dict(status, corrections=None)
    # Even when ready, this hook only describes the trial; it does not rewrite forecasts.
    return dict(status, corrections={"position_bias": "trial_only", "minutes_buckets": "trial_only"})
