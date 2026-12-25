"""Consistency checks for the archive and published mathematical input edition.

The archive ingest must use the forecast's immutable provider ref, never the
moving provider head. Validate the finished pair again before every push.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from hashlib import sha256
import gzip
import json
from pathlib import Path
import re
import sys


def provider_ref(model_receipt):
    ref = model_receipt.get("provider_commit")
    if not isinstance(ref, str) or not re.fullmatch(r"[0-9a-f]{40}", ref):
        raise ValueError("PROVENANCE_MISMATCH: invalid forecast provider commit")
    return ref


def stamp(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() is None:
        raise ValueError("PROVENANCE_MISMATCH: missing timezone")
    return parsed


def verify_pair(root, *, now=None):
    root = Path(root)
    archive_dir = root / "independent_data/archive"
    forecast_dir = root / "exports/metrics_current"
    status = json.loads((archive_dir / "status.json").read_bytes())
    receipt = json.loads((forecast_dir / "receipt.json").read_bytes())
    model_bytes = (archive_dir / "latest.json.gz").read_bytes()
    if not (status["complete"] is True and
            status["sha256"] == sha256(model_bytes).hexdigest()):
        raise ValueError("PROVENANCE_MISMATCH: invalid archive receipt or checksum")
    with gzip.open(archive_dir / "latest.json.gz", "rb") as stream:
        raw = stream.read(25_000_001)
    if len(raw) > 25_000_000:
        raise ValueError("SCHEMA_MISMATCH: oversized archive")
    archive = json.loads(raw)
    model = archive["model_receipt"]
    provider = provider_ref(receipt)
    if not (provider == provider_ref(model) == status["source_commit"] == archive["source_commit"]):
        raise ValueError("PROVENANCE_MISMATCH: archive and forecast provider commits differ")
    if not (model["commit"] == receipt["engine_commit"] and
            str(model["run_id"]) == str(receipt["run_id"]) and
            str(model["run_attempt"]) == str(receipt["run_attempt"]) and
            isinstance(model["sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", model["sha256"]) and
            model["scope"] == receipt["scope"]):
        raise ValueError("PROVENANCE_MISMATCH: archive and published forecast runs differ")
    gw = receipt["start_gameweek"]
    if not (status["next_gameweek"] == archive["next_gameweek"] == gw and
            status["through_gameweek"] == archive["through_gameweek"] == gw - 1 and
            status["model_computed_at"] == archive["model"]["computedAt"] == receipt["calculated_at"] and
            archive["model"]["targetGw"] == gw and
            stamp(archive["model"]["deadlineAt"]) == stamp(receipt["target_deadline"]) and
            archive["model"]["season"].replace("/", "-") == receipt["season"]):
        raise ValueError("PROVENANCE_MISMATCH: archive and forecast target differ")
    now = now or datetime.now(timezone.utc)
    capture, deadline = stamp(receipt["calculated_at"]), stamp(receipt["target_deadline"])
    if capture > now:
        raise ValueError("STALE_EDITION: archive and forecast must be current")
    retained = not (capture <= now < min(deadline, capture + timedelta(hours=12)))
    # The final Actions artifact includes full planning decisions, whereas
    # published provisional metrics are a separate byte representation from
    # the same run. Their byte hashes legitimately differ. Check the public
    # digest and reconcile the actual shared player projection/roster payload.
    with gzip.open(forecast_dir / "current-predictions.json.gz", "rb") as stream:
        raw = stream.read(256 * 1024 * 1024 + 1)
    if len(raw) > 256 * 1024 * 1024:
        raise ValueError("SCHEMA_MISMATCH: oversized forecast")
    if sha256(raw).hexdigest() != receipt["forecast_sha256"]:
        raise ValueError("PROVENANCE_MISMATCH: invalid published forecast checksum")
    doc = json.loads(raw)
    metadata = doc["metadata"]
    for key in ("provider_commit", "season", "start_gameweek", "calculated_at", "target_deadline"):
        if metadata[key] != receipt[key]:
            raise ValueError("PROVENANCE_MISMATCH: published forecast metadata differs")
    def unique(rows, key, value):
        result = {key(r): value(r) for r in rows}
        if len(result) != len(rows):
            raise ValueError("SCHEMA_MISMATCH: duplicate player identity")
        return result
    roster = unique(doc["roster"], lambda r: r["player_id"], lambda r: (r["player_code"],r["team_id"]))
    snapshot = unique(archive["model"]["snapshot"]["players"],lambda r:r["id"],lambda r:(r["code"],r["teamId"]))
    def projection(row):
        return (row["analytical_xpts"],row["expected_minutes"]) if row["coverage"]=="complete" else (None,None)
    expected = unique([r for r in doc["tables"]["player_gameweek"] if r["gameweek"]==gw],
                      lambda r:r["player_id"],projection)
    observed = unique(archive["model"]["predictions"],lambda r:r["playerId"],
                      lambda r:tuple((v["points"],v["expectedMinutes"]) for v in r["gameweeks"] if v["gw"]==gw))
    if roster != snapshot or set(expected) != set(roster) or set(observed) != set(roster) or any(
            observed[pid] != (expected[pid],) for pid in roster):
        raise ValueError("PROVENANCE_MISMATCH: archive and forecast shared player projections differ")
    result = {"status": "partial" if retained else "ok", "source": "Vortex FPL Data",
              "gameweek": gw, "provider_commit": provider, "run_id": receipt["run_id"],
              "forecast_sha256": receipt["forecast_sha256"]}
    if retained:
        result["freshness"] = dict(status="partial", code="STALE_EDITION", current=False,
                                   retained=True,
                                   reason="retaining_last_verified_edition")
    return result


if __name__ == "__main__":
    try:
        print(json.dumps(verify_pair(Path(__file__).resolve().parents[1])))
    except (OSError, KeyError, TypeError, ValueError) as exc:
        # Redacted, stable user-facing status; no tokens, raw provider bodies,
        # or exception paths. Specific validation errors are our own strings.
        reason = str(exc)
        if not reason.startswith(("PROVENANCE_MISMATCH:", "STALE_EDITION:", "SCHEMA_MISMATCH:")):
            reason = "SOURCE_UNAVAILABLE: required edition input could not be verified"
        print("Vortex FPL Data: UNAVAILABLE — " + reason, file=sys.stderr)
        sys.exit(1)
