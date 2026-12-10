#!/usr/bin/env bash
# Refresh observed player stats only; no Drive, publishing, model, or other repo operations.
set -euo pipefail
root="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
output="${1:?Usage: bash automation/refresh_player_statistics.sh OUTPUT_DIRECTORY}"
export PYTHONPATH="$root/fpl_vortex_core/src"
python_bin="${PYTHON_BIN:-python3}"
stage="$(mktemp -d)"
trap 'rm -rf "$stage"' EXIT
"$python_bin" -m fpl_vortex_core.publishing.player_statistics --output "$stage"
"$python_bin" - "$stage" "$output" <<'PY'
from hashlib import sha256
from pathlib import Path
import gzip
import json
import sys

from fpl_vortex_core.publishing.player_statistics import _atomic, verify_export

stage, output = map(Path, sys.argv[1:])
snapshot = verify_export(stage)
pointer = json.loads((stage / "latest.json").read_bytes())
source = stage / pointer["bundle_sha256"] / "player_statistics.json"
raw = source.read_bytes()
compressed = gzip.compress(raw, mtime=0)
if gzip.decompress(compressed) != raw or sha256(raw).hexdigest() != pointer["bundle_sha256"]:
    raise SystemExit("Compressed snapshot did not round-trip")
metadata = dict(snapshot["metadata"])
metadata.pop("non_null_counts")
receipt = dict(metadata, bundle_sha256=pointer["bundle_sha256"],
               csv_sha256=pointer["files"]["csv"], gzip_sha256=sha256(compressed).hexdigest())
output.mkdir(parents=True, exist_ok=True)
_atomic(output / "latest.json.gz", compressed)
_atomic(output / "receipt.json", (json.dumps(receipt, indent=2, sort_keys=True)+"\n").encode())
if sha256((output / "latest.json.gz").read_bytes()).hexdigest() != receipt["gzip_sha256"]:
    raise SystemExit("Snapshot read-back does not match receipt")
PY
