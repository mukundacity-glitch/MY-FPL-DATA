"""Local shadow export only; no canonical promotion or external publishing."""
import hashlib
import json
from pathlib import Path
from ..contracts.validation import validate

def export_shadow(snapshot, schema, root: Path):
    validate(snapshot, schema)
    raw = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    digest = hashlib.sha256(raw).hexdigest()
    directory = root / digest
    directory.mkdir(parents=True, exist_ok=False)
    (directory / "master_forecast.json").write_bytes(raw)
    (directory / "sha256.txt").write_text(digest + "\n")
    return directory
