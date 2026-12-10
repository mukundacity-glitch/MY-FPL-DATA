# Master Engine — phase 1 scaffold (shadow only)

No existing workflow, legacy runner, scheduled job or consumer is changed. This is not a released predictive model. Config YAML files are JSON syntax (valid YAML 1.2).

Run offline from repository root:
    PYTHONPATH=fpl_vortex_core/src python -m unittest discover -s fpl_vortex_core/tests -v
    python design_system/generate.py

The point-in-time loader accepts explicit archived envelopes with observed/effective timestamps, evidence class and canonical payload SHA-256. Existing latest.json.gz is not a historical point-in-time dataset. Convert and audit archived records before any benchmark. The walk-forward interface, official baseline scaffold, metrics, team promotion gate, draft schema and local JSON shadow export do not yet execute the legacy adapters. Player/decision gate thresholds must be preregistered. No real benchmark results are manufactured.

The voice config is extracted from the actual production WC-FH notebook and embedded tts_narration.py. Raw TTS streaming is opt-in only, not a finished parity implementation: provider pacing/retries, normalization/pronunciation, per-scene filtering, word-to-final-PCM alignment and integration still require work. No fixed LUFS target was verified. The standalone fallback has different settings and must not override the production voice.

Design tokens are proposed, source-derived and contrast checked for the listed foreground/background pairs; they are not yet deployed. Legacy source files remain in place. The versioned legacy folder contains two exact MY-FPL-DATA runner copies and source receipts, not a full archive of all notebooks. Parquet, private decision contracts, horizon joint simulation, verified release packaging, complete season rules and all downstream integrations remain pending. Do not promote without real point-in-time benchmarks.

Day 2 source was subsequently resolved by production Drive ID. See docs/day2_audit.md and the isolated exact editorial score adapter. Five offline scaffold tests passed on byte-identical Git blobs; this is not a production integration test.

## Latest evidence and offline tools

See [the Phase 1 acceptance checkpoint](docs/phase1_status.md#independent-acceptance-checkpoint--2026-12-08)
for current status; it supersedes older scaffold notes above.
Use `python -m fpl_vortex_core.shadow --help` for isolated execution. The
JSON/Parquet exporter is local and research-only; it is not a publishing
integration. Nothing in this package enables production or Phase 2.
