"""Reject split-edition output if completing decisions changes the data snapshot."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

MAX_BYTES = 256 * 1024 * 1024
EXCLUDED = frozenset({"decisions", "planning_history"})
RECEIPT_FIELDS = ("run_id", "run_attempt", "engine_commit", "provider_commit", "season",
                  "start_gameweek", "through_gameweek", "calculated_at", "target_deadline",
                  "selected_math", "source_sha256", "rows", "scope", "provider_history_pending")


def _read(directory):
    path = Path(directory)
    receipt = json.loads((path / "receipt.json").read_bytes())
    raw_path = path / "current-predictions.json"
    if raw_path.is_file():
        with raw_path.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
    else:
        with gzip.open(path / "current-predictions.json.gz", "rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES or hashlib.sha256(raw).hexdigest() != receipt["forecast_sha256"]:
        raise ValueError("Edition parity: receipt checksum or byte limit failed")
    def reject(token):
        raise ValueError("Edition parity: nonfinite JSON token")
    doc = json.loads(raw, parse_constant=reject)
    # Compare complete content by field, at immutable canonical JSON precision;
    # do not relax the comparison to rounding or a subset of sampled players.
    digests = {
        key: hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False,
            separators=(",", ":")).encode()).hexdigest()
        for key, value in doc.items() if key not in EXCLUDED
    }
    return receipt, digests


def verify_parity(planning_directory, final_directory):
    a, a_fields = _read(planning_directory)
    b, b_fields = _read(final_directory)
    if any(a.get(k) != b.get(k) for k in RECEIPT_FIELDS):
        raise ValueError("Edition parity: receipt provenance differs")
    changed = sorted(k for k in a_fields.keys() | b_fields.keys() if a_fields.get(k) != b_fields.get(k))
    if changed:
        raise ValueError("Edition parity: frozen forecast changed: " + ", ".join(changed))
    return a["run_id"]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("planning", type=Path)
    p.add_argument("final", type=Path)
    args = p.parse_args()
    print("Verified immutable forecast parity for run", verify_parity(args.planning, args.final))
