"""Read-only release policy checks and the first FDR edition rehearsal reader."""

from dataclasses import dataclass
from datetime import datetime, timedelta
import gzip
from hashlib import sha256
from io import BytesIO
import json
from math import isclose
import re
from types import MappingProxyType

from . import metrics

REPOSITORY = "mukundacity-glitch/MY-FPL-DATA"
MAX_AGE = timedelta(hours=12)
MAX_JSON_BYTES = 32_000_000
CURRENT_DRAFT_SCOPE = "verified_live_draft_no_consumer_activation"
_FLAGS = ("production_release_enabled", "consumer_migration_enabled", "runtime_enforcement_installed")


class EditionError(ValueError):
    """Failure with a code suitable for a consumer's operator diagnostic."""

    def __init__(self, code, reason):
        super().__init__(reason)
        self.code = code


@dataclass(frozen=True)
class FdrPins:
    """Independently verified checkout, source commit, receipt, and byte identities."""

    engine_ref: str
    engine_commit: str
    edition_commit: str
    producer_commit: str
    provider_commit: str
    run_id: str
    run_attempt: str
    policy_sha256: str
    planning_sha256: str
    official_archive_sha256: str


def _need(condition, code, reason):
    if not condition:
        raise EditionError(code, reason)


def _hex(value, size):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{%d}" % size, value) is not None


def _integer(value, lower=1, upper=None):
    return type(value) is int and value >= lower and (upper is None or value <= upper)


def _instant(value):
    try:
        result = value if isinstance(value, datetime) else datetime.fromisoformat(value)
        if result.utcoffset() is not None:
            return result
    except (ValueError, TypeError):
        pass
    raise EditionError("SCHEMA_MISMATCH", "Expected an explicit zoned timestamp")


def _unique_fields(pairs):
    result = {}
    for key, value in pairs:
        _need(key not in result, "SCHEMA_MISMATCH", "Duplicate JSON field")
        result[key] = value
    return result


def _reject_constant(_):
    raise EditionError("SCHEMA_MISMATCH", "Nonfinite JSON number")


def _read(raw, digest, name, *, compressed=False):
    _need(type(raw) is bytes and 0 < len(raw) <= MAX_JSON_BYTES,
          "SCHEMA_MISMATCH", name + " bytes missing or out of bounds")
    _need(_hex(digest, 64) and sha256(raw).hexdigest() == digest,
          "PROVENANCE_MISMATCH", name + " digest mismatch")
    try:
        if compressed:
            with gzip.GzipFile(fileobj=BytesIO(raw)) as stream:
                raw = stream.read(MAX_JSON_BYTES + 1)
            _need(len(raw) <= MAX_JSON_BYTES, "SCHEMA_MISMATCH", name + " expands beyond allowed size")
        value = json.loads(raw, object_pairs_hook=_unique_fields, parse_constant=_reject_constant)
    except EditionError:
        raise
    except (ValueError, OSError, EOFError, RecursionError) as exc:
        raise EditionError("SCHEMA_MISMATCH", name + " is not a valid JSON document") from exc
    _need(type(value) is dict, "SCHEMA_MISMATCH", name + " must be a JSON object")
    return value


def _dict(value, reason):
    _need(type(value) is dict, "SCHEMA_MISMATCH", reason)
    return value


def _source_pins(pins):
    _need(isinstance(pins, FdrPins), "MISSING_INPUT", "Trusted pins required")
    _need(all(_hex(getattr(pins, key), 40) for key in
              ("engine_commit", "edition_commit", "producer_commit", "provider_commit")),
          "PROVENANCE_MISMATCH", "Trusted pins must be full immutable commits")
    _need(all(isinstance(getattr(pins, key), str) and
              re.fullmatch(r"[1-9][0-9]*", getattr(pins, key)) for key in ("run_id", "run_attempt")),
          "PROVENANCE_MISMATCH", "Expected a pinned runner attempt")


def verify_engine_policy(policy_bytes, *, pins, purpose):
    """Verify a trusted policy. A production result is only an engine-level gate.

    The caller must separately authenticate the package/checkout and approvals
    for an individual consumer. This helper never authorizes a publication.
    """
    _source_pins(pins)
    policy = _read(policy_bytes, pins.policy_sha256, "engine policy")
    _need(type(policy.get("policy_schema")) is int and policy["policy_schema"] == 1 and
          policy.get("canonical_repository") == REPOSITORY,
          "PROVENANCE_MISMATCH", "Unrecognized engine policy")
    engine = _dict(policy.get("target_engine"), "Missing engine rule")
    state = _dict(policy.get("activation"), "Missing activation rule")
    archive = _dict(policy.get("archive"), "Missing archive rule")
    consumer = _dict(policy.get("consumers_after_cutover"), "Missing consumer rule")
    _need(engine.get("package") == "vortex_math" and
          engine.get("initial_candidate_version") == metrics.VERSION and
          isinstance(pins.engine_ref, str) and bool(pins.engine_ref.strip()) and
          not pins.engine_ref.startswith(("archive/", "refs/heads/archive/")) and
          pins.engine_commit != archive.get("baseline_commit"),
          "PROVENANCE_MISMATCH", "Unexpected engine identity or legacy archive")
    _need(archive.get("production_use_after_cutover") is False and
          archive.get("automatic_fallback_allowed") is False and
          archive.get("automatic_rollback_to_legacy_allowed") is False and
          consumer.get("local_canonical_math_allowed") is False and
          consumer.get("legacy_math_import_allowed") is False and
          consumer.get("silent_fallback_allowed") is False and
          state.get("require_per_consumer_release_receipt") is True,
          "PROVENANCE_MISMATCH", "Engine policy permits an unsafe fallback or missing receipt")
    _need(all(type(state.get(flag)) is bool for flag in _FLAGS),
          "SCHEMA_MISMATCH", "Missing activation flags")
    if purpose == "production":
        _need(all(state[flag] for flag in _FLAGS) and
              engine.get("release_status") == "approved_production" and
              engine.get("approved_production_ref") == pins.engine_ref and
              engine.get("approved_production_engine_commit") == pins.engine_commit,
              "SOURCE_UNAVAILABLE", "Engine is not approved for production")
    else:
        _need(purpose == "rehearsal" and engine.get("candidate_ref") == pins.engine_ref,
              "PROVENANCE_MISMATCH", "Engine is not the selected rehearsal candidate")


def _fixture_identity(row, kind):
    _dict(row, "Invalid fixture row")
    if kind == "archive":
        values = tuple(row.get(k) for k in ("id", "event", "team_h", "team_a", "kickoff_time"))
    else:
        values = tuple(row.get(k) for k in ("fixture_id", "gameweek", "home_team_id", "away_team_id", "kickoff_time"))
    pid, gw, home, away, kickoff = values
    _need(_integer(pid) and _integer(gw, 1, 38) and _integer(home) and _integer(away) and home != away,
          "SCHEMA_MISMATCH", "Invalid fixture or club identity")
    return pid, gw, home, away, _instant(kickoff)


def _schedule(archive, gameweek, through):
    rows = archive.get("fixtures")
    _need(type(rows) is list and bool(rows), "COVERAGE_GAP", "Missing official fixture schedule")
    schedule = {}
    pending = []
    seen = set()
    for f in rows:
        pid = _dict(f, "Invalid official fixture").get("id")
        _need(_integer(pid) and pid not in seen, "COVERAGE_GAP", "Duplicate official fixture")
        seen.add(pid)
        gw = f.get("event")
        if gw is None:
            pending.append(pid)
            continue
        _need(_integer(gw, 1, 38), "SCHEMA_MISMATCH", "Invalid official fixture gameweek")
        if not gameweek <= gw <= through:
            continue
        if not f.get("kickoff_time"):
            pending.append(pid)
            continue
        _need(f.get("started") is False and f.get("finished") is False,
              "STALE_EDITION", "The official snapshot already has an in-play or completed fixture")
        schedule[pid] = _fixture_identity(f, "archive")
    return schedule, tuple(sorted(pending))


def open_fdr_rehearsal(policy_bytes, planning_bytes, official_archive_bytes,
                       *, pins, season, gameweek, deadline, now):
    """Verify official schedule and pinned hub rates, then evaluate shared FDR math.

    This contract consumes the current draft source format and never returns
    production authorization. The source rate producer and the V6 calculation
    package are deliberately separate identities in the output receipt.
    """
    verify_engine_policy(policy_bytes, pins=pins, purpose="rehearsal")
    planning = _read(planning_bytes, pins.planning_sha256, "planning input")
    archive = _read(official_archive_bytes, pins.official_archive_sha256, "official archive", compressed=True)
    receipt = _dict(planning.get("receipt"), "Missing forecast receipt")
    _need(type(planning.get("version")) is int and planning["version"] == 1 and
          planning.get("status") == "provisional" and
          type(receipt.get("schema_version")) is int and receipt["schema_version"] == 1 and
          receipt.get("scope") == CURRENT_DRAFT_SCOPE,
          "SCHEMA_MISMATCH", "Unsupported draft edition")
    _need(receipt.get("engine_commit") == pins.producer_commit and
          receipt.get("provider_commit") == pins.provider_commit and
          archive.get("source_commit") == pins.provider_commit and
          receipt.get("run_id") == pins.run_id and receipt.get("run_attempt") == pins.run_attempt and
          _hex(receipt.get("forecast_sha256"), 64),
          "PROVENANCE_MISMATCH", "Mixed source provider, forecast commit or runner attempt")
    source_hashes = _dict(receipt.get("source_sha256"), "Missing source identities")
    _need({"bootstrap-static/", "fixtures/"} <= source_hashes.keys() and
          all(_hex(value, 64) for value in source_hashes.values()),
          "PROVENANCE_MISMATCH", "Malformed source digests")
    _need(_integer(gameweek, 1, 38) and type(receipt.get("start_gameweek")) is int and
          receipt["start_gameweek"] == gameweek and type(archive.get("next_gameweek")) is int and
          archive["next_gameweek"] == gameweek and
          receipt.get("season") == season,
          "PROVENANCE_MISMATCH", "Wrong season or target gameweek")
    events = _dict(archive.get("bootstrap"), "Missing official bootstrap").get("events")
    _need(type(events) is list and all(type(x) is dict and _integer(x.get("id"), 1, 38) for x in events),
          "COVERAGE_GAP", "Invalid official deadlines")
    by_gw = {x["id"]: x for x in events}
    _need(len(by_gw) == len(events) and 1 in by_gw and gameweek in by_gw,
          "COVERAGE_GAP", "Missing or duplicate official deadline")
    year = _instant(by_gw[1].get("deadline_time")).year
    target = _instant(deadline)
    _need(season == f"{year}-{(year + 1) % 100:02d}" and
          _instant(receipt.get("target_deadline")) == target == _instant(by_gw[gameweek].get("deadline_time")),
          "PROVENANCE_MISMATCH", "Independent season or deadline does not match")
    clock = _instant(now)
    issued = _instant(receipt.get("calculated_at"))
    captured = _instant(archive.get("source_snapshot_at"))
    _need(clock < target and all(t <= clock < t + MAX_AGE for t in (issued, captured)),
          "STALE_EDITION", "Expired, future or post-deadline edition")
    through = receipt.get("through_gameweek")
    _need(_integer(through, gameweek, 38), "COVERAGE_GAP", "Invalid fixture horizon")
    schedule, pending = _schedule(archive, gameweek, through)
    counts = _dict(receipt.get("rows"), "Missing forecast row counts")
    rows = planning.get("fixtures")
    _need(type(rows) is list and _integer(counts.get("team_fixture"), 0) and
          counts["team_fixture"] == len(rows) == len(schedule),
          "COVERAGE_GAP", "Missing or additional FDR fixtures")
    result = {}
    for row in rows:
        identity = _fixture_identity(row, "plan")
        pid = identity[0]
        _need(pid not in result and identity == schedule.get(pid) and identity[-1] > clock,
              "COVERAGE_GAP", "Mismatched or duplicate fixture or kickoff")
        try:
            values = metrics.fdr_fixture(row.get("model_lambda_home"), row.get("model_lambda_away"))
        except (ValueError, TypeError, OverflowError) as exc:
            raise EditionError("INVALID_METRIC", "Invalid fixture goal rates") from exc
        for field in ("home_clean_sheet_probability", "away_clean_sheet_probability", "overall_fdr_home", "overall_fdr_away"):
            given = row.get(field)
            lower, upper = (0, 1) if field.endswith("probability") else (1, 5)
            _need(type(given) in (float, int) and lower <= given <= upper and
                  isclose(given, values[field], rel_tol=0, abs_tol=1e-10),
                  "INVALID_METRIC", "Fixture probability or rating is inconsistent with the goal rates")
        result[pid] = MappingProxyType({"gameweek": identity[1], "home_team_id": identity[2],
                                       "away_team_id": identity[3], "kickoff": identity[4], "fdr": values})
    return MappingProxyType({
        "source_repository": REPOSITORY, "scope": "private_rehearsal", "production_enabled": False,
        "edition_commit": pins.edition_commit, "engine_commit": pins.engine_commit,
        "engine_version": metrics.VERSION, "engine_ref": pins.engine_ref, "policy_sha256": pins.policy_sha256,
        "source_forecast_engine_commit": pins.producer_commit, "provider_commit": pins.provider_commit,
        "planning_sha256": pins.planning_sha256, "official_archive_sha256": pins.official_archive_sha256,
        "source_run_id": pins.run_id, "source_run_attempt": pins.run_attempt,
        "season": season, "gameweek": gameweek, "through_gameweek": through,
        "deadline": target, "pending_fixture_ids": pending,
        "fixtures": MappingProxyType(dict(sorted(result.items()))),
    })
