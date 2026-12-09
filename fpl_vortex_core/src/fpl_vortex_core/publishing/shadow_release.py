"""Atomic pointer for verified local Master bundles. Never a production publisher."""
from datetime import timedelta
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import tempfile

from ..benchmark.fdr_cycle import canonical
from ..ingestion.point_in_time import instant
from ..master import PROFILE, read

POINTER = "shadow-latest.json"
SCHEMA = "vortex-shadow-pointer-v1"


def _digest(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("Expected a lowercase SHA-256 identity")
    return value


def _get(root):
    path = root / POINTER
    if path.is_symlink():
        raise ValueError("Unsafe shadow pointer")
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return None, None
    ptr = json.loads(raw)
    if (set(ptr) != {"schema", "scope", "revision", "current", "previous", "updated_at"}
            or ptr["schema"] != SCHEMA or ptr["scope"] != "shadow_only"
            or type(ptr["revision"]) is not int or ptr["revision"] < 1
            or ptr["current"] == ptr["previous"]):
        raise ValueError("Malformed shadow pointer")
    _digest(ptr["current"])
    if ptr["previous"] is not None:
        _digest(ptr["previous"])
    instant(ptr["updated_at"])
    return ptr, sha256(raw).hexdigest()


def _admit(root, digest, *, as_of, season, gameweek, max_age_hours, contract_sha256):
    if type(gameweek) is not int or not 1 <= gameweek <= 38:
        raise ValueError("Invalid shadow target gameweek")
    if type(max_age_hours) is not int or not 1 <= max_age_hours <= 24:
        raise ValueError("Shadow age limit must be 1–24 hours")
    doc = read(root / _digest(digest), expected_sha256=digest)
    meta = doc["metadata"]
    if (meta["schema_version"] != PROFILE["version"] or meta["production_release_enabled"] is not False
            or meta["model_promotion_allowed"] is not False or meta["season"] != season
            or type(meta["gameweek"]) is not int or meta["gameweek"] != gameweek
            or meta["shared_contract_sha256"] != _digest(contract_sha256)):
        raise ValueError("Wrong shadow target, profile or contract")
    generation, frozen, roster, deadline = map(instant, (meta["fixture_generated_at"],
        meta["original_forecast_frozen_at"], meta["roster_observed_at"], meta["target_deadline"]))
    if not (max(generation, roster) <= frozen <= as_of < deadline):
        raise ValueError("Shadow bundle is future-dated or past the target deadline")
    if as_of - min(generation, roster) > timedelta(hours=max_age_hours):
        raise ValueError("Shadow bundle is stale")
    return doc


def resolve(root, *, as_of, season, gameweek, contract_sha256, max_age_hours=12):
    """Read a whole pointer then revalidate its immutable target; never fall back."""
    root = Path(root)
    pointer, token = _get(root)
    clock = instant(as_of)
    if pointer is None:
        raise FileNotFoundError("No verified shadow bundle selected")
    if instant(pointer["updated_at"]) > clock:
        raise ValueError("Shadow pointer comes from a later check")
    doc = _admit(root, pointer["current"], as_of=clock, season=season,
                 gameweek=gameweek, max_age_hours=max_age_hours, contract_sha256=contract_sha256)
    return pointer, token, doc


def _atomic(root, raw):
    fd, name = tempfile.mkstemp(prefix=".shadow-pointer-", dir=root)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, root / POINTER)
        fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        Path(name).unlink(missing_ok=True)


def select(root, *, expected_pointer_sha256, as_of, season, gameweek,
           contract_sha256, digest=None, rollback=False, max_age_hours=12):
    """Compare-and-swap a shadow pointer. Rollback also requires a valid fresh bundle.

    The caller supplies the assessment clock and intended season/gameweek. Historical
    runs may use their original clock; doing so never makes them live releases.
    """
    root = Path(root)
    clock = instant(as_of)
    if rollback == (digest is not None):
        raise ValueError("Specify a digest or request a rollback")
    if expected_pointer_sha256 is not None:
        _digest(expected_pointer_sha256)
    fd = os.open(root / ".shadow-latest.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "rb") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        current, token = _get(root)
        if token != expected_pointer_sha256:
            raise ValueError("Shadow pointer changed; reread before updating")
        if current is not None and clock < instant(current["updated_at"]):
            raise ValueError("Shadow pointer cannot be updated with an earlier clock")
        previous = current["current"] if current else None
        if rollback:
            if current is None or current["previous"] is None:
                raise ValueError("No previous shadow bundle")
            digest = current["previous"]
        doc = _admit(root, digest, as_of=clock, season=season, gameweek=gameweek,
                     max_age_hours=max_age_hours, contract_sha256=contract_sha256)
        if previous == digest:
            return current, token
        if previous and not rollback:
            # Do not implicitly go backward. The current package may be stale
            # but still readable to compare ordering; corrupt current packages
            # require the explicit, independently verified rollback path.
            prior = read(root / previous, expected_sha256=previous)["metadata"]
            meta = doc["metadata"]
            if instant(meta["fixture_generated_at"]) < instant(prior["fixture_generated_at"]):
                raise ValueError("Older generation requires explicit rollback")
        pointer = dict(schema=SCHEMA, scope="shadow_only", revision=(current["revision"] + 1 if current else 1),
                       current=digest, previous=previous, updated_at=clock.isoformat())
        raw = canonical(pointer) + b"\n"
        _atomic(root, raw)
        return pointer, sha256(raw).hexdigest()


def main():
    """A deliberately local CLI; no network operations or production switches."""
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("inspect", "select", "rollback"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--season", required=True)
    parser.add_argument("--gameweek", type=int, required=True)
    parser.add_argument("--contract", required=True, help="Expected shared contract SHA-256")
    parser.add_argument("--max-age-hours", type=int, default=12)
    parser.add_argument("--digest", help="Bundle SHA-256 to select")
    parser.add_argument("--expected", help="Pointer SHA-256; omit only for first selection")
    args = parser.parse_args()
    opts = dict(as_of=args.as_of, season=args.season, gameweek=args.gameweek,
                contract_sha256=args.contract, max_age_hours=args.max_age_hours)
    if args.action == "inspect":
        if args.digest or args.expected:
            parser.error("inspect does not take --digest or --expected")
        pointer, token, _ = resolve(args.root, **opts)
    else:
        pointer, token = select(args.root, expected_pointer_sha256=args.expected,
                                digest=args.digest, rollback=args.action == "rollback", **opts)
    print(canonical(dict(pointer=pointer, pointer_sha256=token)).decode())


if __name__ == "__main__":
    main()
