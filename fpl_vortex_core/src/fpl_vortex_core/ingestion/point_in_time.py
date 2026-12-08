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

def load_as_of(directory: Path, deadline: str):
    cutoff = instant(deadline)
    eligible = []
    for path in sorted(directory.glob("*.json")):
        item = json.loads(path.read_text())
        observed = instant(item["observed_at"])
        effective = instant(item["effective_at"])
        if observed >= cutoff or effective >= cutoff:
            continue
        if item["evidence_class"] not in ("original", "point_in_time"):
            continue
        payload = json.dumps(item["payload"], sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        if hashlib.sha256(payload).hexdigest() != item["sha256"]:
            raise ValueError("Point-in-time payload checksum mismatch")
        eligible.append((observed, path.name, item))
    if not eligible:
        raise ValueError("No eligible pre-deadline evidence")
    return max(eligible, key=lambda x: (x[0], x[1]))[2]
