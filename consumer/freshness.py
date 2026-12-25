"""Edition freshness: current window plus retained last-verified edition."""
from datetime import timedelta

FRESH_MAX_AGE = timedelta(hours=12)
SITE_BLANK_AGE = timedelta(hours=8)
RETAIN_UNTIL_DEADLINE = True

POLICY = {
    "fresh_max_age_hours": 12,
    "site_legacy_blank_hours": 8,
    "retain_last_verified_until_deadline": True,
    "retain_last_verified_after_deadline": True,
    "default_allow_retain": True,
    "stale_code": "STALE_EDITION",
    "post_deadline_rejected": False,
}


def classify(captured, now, deadline, *, allow_retain=True):
    """Return freshness state for one edition clock.

    Fresh editions are current. By default a last verified edition is retained
    after the fresh window, including after the recorded deadline when a newer
    edition has not been published yet. Callers that need a strict fresh
    edition pass ``allow_retain=False``.
    """
    if captured > now:
        return dict(status="unavailable", code="STALE_EDITION", current=False,
                    retained=False, reason="future_capture")
    age = now - captured
    post_deadline = now >= deadline
    if age <= FRESH_MAX_AGE and not post_deadline:
        return dict(status="ok", code=None, current=True, retained=False, reason=None)
    if allow_retain:
        if post_deadline:
            return dict(status="partial", code="STALE_EDITION", current=False, retained=True,
                        reason="post_deadline_retaining_last_verified_edition")
        return dict(status="partial", code="STALE_EDITION", current=False, retained=True,
                    reason="scheduled_refresh_late_retaining_last_verified_edition")
    if post_deadline:
        return dict(status="unavailable", code="STALE_EDITION", current=False,
                    retained=False, reason="post_deadline_or_future_capture")
    return dict(status="unavailable", code="STALE_EDITION", current=False,
                retained=False, reason="edition_older_than_fresh_window")
