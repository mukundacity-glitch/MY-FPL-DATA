"""Strict time admission. No reconstruction from current bootstrap."""
from datetime import datetime
import hashlib
import json
from pathlib import Path

def instant(value):
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if t.tzinfo is None or t.utcoffset() is None:
        raise ValueError("Timestamp must include timezone")
    return t
