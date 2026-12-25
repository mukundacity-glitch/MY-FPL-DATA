"""Edition freshness: current window plus retained last-verified edition."""
from datetime import timedelta

FRESH_MAX_AGE = timedelta(hours=12)
SITE_BLANK_AGE = timedelta(hours=8)
RETAIN_UNTIL_DEADLINE = True

POLICY = {
    "fresh_max_age_hours": 12,
    "site_legacy_blank_hours": 8,
    "retain_last_verified_until_deadline": True,
    "stale_code": "STALE_EDITION",
    "post_deadline_rejected": True,
}


def classify(captured, now, deadline, *, allow_retain=False):
    """Return freshness state for one edition clock.

    Fresh editions are current. After the fresh window, a last verified
    edition may be retained until the official deadline with an explicit
    stale diagnostic. Post-deadline editions are never current.
    """
    if captured > now or now >= deadline:
        return dict(status="unavailable", code="STALE_EDITION", current=False,
                    retained=False, reason="post_deadline_or_future_capture")
    age = now - captured
    if age <= FRESH_MAX_AGE:
        return dict(status="ok", code=None, current=True, retained=False, reason=None)
    if allow_retain and RETAIN_UNTIL_DEADLINE and now < deadline:
        return dict(status="partial", code="STALE_EDITION", current=False, retained=True,
                    reason="scheduled_refresh_late_retaining_last_verified_edition")
    return dict(status="unavailable", code="STALE_EDITION", current=False,
                retained=False, reason="edition_older_than_fresh_window")
