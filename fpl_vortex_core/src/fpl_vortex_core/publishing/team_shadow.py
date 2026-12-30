"""Build and verify a research snapshot from actual archived team forecasts."""

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

from ..adapters.fdr_archive import fdr_archive_evidence, run_archived_fdr
from ..ingestion.point_in_time import instant
from .bundle import export_bundle, verify_bundle
from .snapshot import _canonical


def export_archived_team(root, archive, expected_sha256, output, *, generated_at=None):
    """Offline team-only canonical JSON/Parquet. No simulated player quantiles."""
    root = Path(root)
    evidence = fdr_archive_evidence(archive, expected_sha256=expected_sha256)
    data = evidence["payload"]
    observed = instant(evidence["observed_at"])
    now = instant(generated_at) if generated_at is not None else datetime.now(timezone.utc)
    deadline = instant(data["target_deadline"])
    if now < observed:
        raise ValueError("Cannot generate before the archive was observed")
    rendered = run_archived_fdr(root, archive, expected_sha256=expected_sha256)
    forecasts = sorted(rendered["predictions"], key=lambda row: (row["fixture_id"], row["team_id"]))
    source_root = root / "legacy_benchmarks/v1/youtube/fpl_fdr"
    sources = {}
    for name in ("strength.py", "temporal.py", "probabilities.py"):
        sources[name] = sha256((source_root / name).read_bytes()).hexdigest()
    blocked = dict(model_id="not-run", version="not-run", code_revision="not-run",
                   config_sha256=sha256(b"not-run").hexdigest(), validation_report_sha256=None)
    snap = {
        "schema_version": "1.0.0-draft",
        "season": data["season"],
        "gameweek": data["target_gameweek"],
        "forecast_mode": "historical_replay",
        "data_cutoff_timestamp": observed.isoformat(),
        "generated_at": now.isoformat(),
        "target_deadline": deadline.isoformat(),
        "valid_until": deadline.isoformat(),
        "model_version": "fdr_archived_strength_raw_v1",
        "rules_version": "team-shadow-only-v1",
        "scenario_id": "one_gameweek_team_only",
        "rng_seed": 0,  # No random draws are used by this export.
        "versions": {
            "team": dict(model_id="fdr_archived_strength_raw_v1", version="1",
                         code_revision=sha256(_canonical(sources)).hexdigest(),
                         config_sha256=sha256((source_root / "config.json").read_bytes()).hexdigest(),
                         validation_report_sha256=None),
            "player": blocked.copy(), "decision": blocked.copy(),
        },
        "sources": [
            dict(source_id="independent_archive", provider="MY-FPL-DATA",
                 uri="independent_data/archive/latest.json.gz",
                 observed_at=observed.isoformat(), effective_at=evidence["effective_at"],
                 sha256=expected_sha256, evidence_class="point_in_time"),
        ],
        "quality": dict(release_status="research_only", observations_status="unavailable",
                        team_forecast_status="research_only", player_forecast_status="blocked",
                        decision_status="blocked", missing_sources=["validated_player_model", "validated_decision_model"],
                        warnings=["Archived team research only. No production, player, or decision outputs."]),
        "fixtures": [
            dict(fixture_id=row["id"], gameweek=row["event"], kickoff_utc=row["kickoff"],
                 home_team_id=row["home"], away_team_id=row["away"], status="scheduled")
            for row in sorted(data["fdr_fixtures"], key=lambda row: row["id"])
        ],
        "team_fixture_forecasts": [
            dict(row, official_fdr=None, market_weight=None, unavailable_reason=None,
                 fdr_scale_version="archived_fdr_thresholds_v1") for row in forecasts
        ],
        **{name: [] for name in ("actual_fixtures", "actual_player_fixtures", "player_fixture_forecasts",
                                 "player_gameweek_forecasts", "player_horizon_forecasts",
                                 "team_horizon_forecasts", "table_artifacts")},
    }
    snap["snapshot_id"] = sha256(_canonical(snap)).hexdigest()
    schema = json.loads((root / "schemas/master_forecast.schema.json").read_bytes())
    artifact = export_bundle(snap, schema, output)
    if verify_bundle(artifact, schema) != snap:
        raise RuntimeError("Canonical team shadow export did not round-trip")
    return artifact
