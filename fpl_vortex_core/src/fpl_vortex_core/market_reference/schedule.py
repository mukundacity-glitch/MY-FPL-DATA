"""Verified schedule enrichment; PL intervals never masquerade as full recovery."""
from __future__ import annotations

import os
import unicodedata
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse


def instant(value: str) -> datetime:
    """Parse an explicitly zoned instant and normalise to UTC."""
    result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if result.tzinfo is None:
        raise ValueError('Schedule timestamps require a timezone')
    return result.astimezone(timezone.utc)


LEAD_IN_DAYS = 7

