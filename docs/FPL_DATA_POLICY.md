# Vortex FPL Data — Master Operating Policy

**Decision:** 2026-12-18. **Canonical repository:** `mukundacity-glitch/MY-FPL-DATA`. **Required product name:** Vortex FPL Data.

Vortex FPL Data is the independent, owner-maintained Vortex data and mathematical engine. It is not the official Fantasy Premier League service and does not imply Premier League affiliation or endorsement. The official FPL API and official FPL observations are external input sources, distinct from Vortex FPL Data forecasts and operating policy. Use the full product name for all future user-facing outputs and policy references; keep technical repository, package, internal version and schema identifiers unchanged.

## Release status (do not confuse policy with deployment)

The owner-approved target is one unified mathematical engine (internal V6, package `vortex_math`). The V6.0.0 candidate is on [research/unified-math-v6](https://github.com/mukundacity-glitch/MY-FPL-DATA/tree/research/unified-math-v6); the [candidate evidence](https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/research/unified-math-v6/research/v6/README.md) records five candidate tests and six separate shadow tests, 15,709 player-fixture rows and 230 team-fixture rows. This is not a certification of every historical algorithm, every metric, a production release, or downstream migration. The GW16 sample is provisional. The branch is isolated from main; full integration and end-to-end release validation remain pending. Do not describe V1–V5 as fully migrated or retired at runtime until each migration is verified. Existing authorized workflows keep their approved behavior until their own cutover gate passes; no new legacy consumers may be introduced. This policy does not authorize any production cutover, schedule change, publish, or deployment.

## Non-negotiable architecture after validated cutover

1. Vortex FPL Data is the sole authority for model-derived FPL data: player/team forecasts, xPts, xMins, xG, xA, xGI, probabilities, FDR, DEFCON, and other metrics as supported by the validated contract. There is one approved active engine/release at a time. Any mathematical fix, enhancement, or new metric is implemented, tested and released centrally. No consumer may recompute or substitute canonical mathematics. Legitimate presentation, formatting, filtering, aggregation permitted by the contract, user-specific decisions and UI/application logic remain local.
2. Human-facing names, documentation, UI, graphics, captions and outputs refer to **Vortex FPL Data**, not V1–V5 or V6. Internal package versions, immutable release/commit IDs and research evidence stay available for reproducibility and incident diagnosis. Versioning is not eliminated.
3. V1–V5 are protected historical evidence and rollback backups only after cutover. Follow [ARCHIVE.md](../ARCHIVE.md). Never modify, delete, import, execute in a scheduled/production workflow, dynamically select or fall back to historical engines. No fresh predictions from snapshots or competing models. Owner-authorized offline historical audit/reproduction only. No automatic rollback to V1–V5. Keep existing approved pre-cutover consumers until validated, then remove/disable their obsolete runtime entry points without destroying archives.
4. All consuming repos (website, YouTube Day 1–3/WC/FH/FDR/XG-DEFCON, Telegram, Discord, X, Shorts, other FPL tools) must read the same reviewed Vortex FPL Data interface documented in [consumer/README.md](../consumer/README.md) and the stable [catalog](../consumer/consumer.json). Read-only access; no credential sharing, no vendored prediction logic, no silent substitute. Official observations and non-mathematical facts may retain their authorized primary data sources. Pin a single source edition per run; check expected season, GW, official deadline, schema, metric units and null semantics, source hashes, engine/release and provenance, freshness, identity, fixture coverage (including blanks/doubles), before use.
5. Post-cutover, the machine-readable [engine policy](../consumer/engine-policy.json) is to be read by consumer adapters and CI. Reject unauthorized refs, engine identity, archives, mismatched editions, stale/invalid input, and legacy runtime imports or fallback code. This file describes the intended contract; it is not itself an executable barrier. Wire and test the check before declaring any consumer migrated. Do not confuse the current catalog version or design profile version with the internal mathematical engine version.

## Continuity and visible diagnostics (degrade safely, do not silently fail)

The objective is uninterrupted scheduled workflow operation, not to guarantee a network, scheduler or external provider can never fail. Preserve schedules, output formats, audience/privacy settings, rendering and delivery logic. Isolate per-field/per-section failures so independent valid content and work can finish. Retry transient failures with bounded backoff and idempotency; never retry invalid mathematical values as if they were a transient success. Schedule eligibility and existing duplicate prevention must remain intact.

- Healthy: output validated data, record exact edition, commit/run and verification receipt.
- Partial: continue independent validated sections using the same pinned edition; mark affected values unavailable (null / N/A, never zero or a guessed prediction), and omit misleading rankings, totals or recommendations derived from them. Output a concise DATA NOTE next to the affected section or in the output report and include a structured diagnostic.
- Unavailable/invalid critical data: suppress only the affected calculation/render/publication; continue independent safe work and emit a status-only result/diagnostic to the existing authorized operator destination, rather than publishing invented or unverified predictions. A website remains navigable and explicitly shows unavailable/stale status; historical displays must be labeled as such and not pass as current forecasts. No automated public alert/post is authorized by this policy. No fallback to V1–V5 or competing mathematics. A previous validated Vortex FPL Data release or edition may be reused only if explicitly approved and all current provenance, season, deadline and freshness checks pass; otherwise treat it as historical, not current.
- Report every partial/blocked run, including suppressed output, in a run summary and diagnostic artifact/log; do not silently report success or hide failure. Report delivery failures separately and preserve idempotency.

Minimum human-facing DATA NOTE:
```text
Vortex FPL Data: PARTIAL / UNAVAILABLE
Affected: <metric or output / player / fixture>
Reason: <short verified reason>; action: <omitted / retry / central repair>
Reference: <season, GW, edition/run ID>
```
Minimum structured diagnostic (all times UTC; sanitize secrets, tokens and personal data):

| Field | Meaning |
|---|---|
| status | ok, partial, unavailable |
| code | SOURCE_UNAVAILABLE, STALE_EDITION, PROVENANCE_MISMATCH, SCHEMA_MISMATCH, INVALID_METRIC, MISSING_INPUT, COVERAGE_GAP, ENGINE_ERROR, DELIVERY_ERROR |
| source / consumer / workflow | Canonical producer, consumer repo and job/run ID |
| season / gameweek / detected_at | Expected run context (if unknown, say null) |
| edition_id / engine_commit / source_ref | Reviewed identity when known, otherwise null |
| affected / reason | Metrics, fixtures/players/sections and observed validation error |
| action / retryable | Continued, omitted, blocked, retried, or central repair requested; whether retry is safe |
| receipt / evidence | Existing authorized run log, artifact or link that enables investigation |

Fix a mathematical defect in Vortex FPL Data, reproduce it, add a regression case, validate inputs and outputs, and promote a verified centralized patch. Do not introduce a consumer-side mathematical patch or resurrect archived engines. Repair non-math consumer/delivery/infrastructure defects at their actual source. Alert the owner using existing authorized channels; do not change publication permissions or expose credentials.

## P0/P1 release gates (subsequent work; not performed here)

Before activation, inventory each consumer's workflow/entry point, existing math imports, branch/ref, source, outputs, freshness/deduplication and last approved baseline. Test the canonical producer and actual consumer reader against representative outputs, nulls and missing/extra fields, wrong season/GW/version/hash, stale editions, blank/double fixtures, unavailable upstream, malformed values, and partial/critical failures. Verify numerical and schema compatibility, honest diagnostic notes, regression and publication safety in isolated/dry-run environments. Record the exact producer and consumer commits, immutable edition, test receipts, output sample and remaining limitations. Approve each consumer independently; only then switch its canonical source, block its legacy math runtime, and verify real scheduled continuity. Verify the final website deployment and actual URL only after the website gates pass. Work one writable repository at a time. No P0/P1 completion may be claimed without evidence.

## Maintainership

Read this document and [AGENTS.md](../AGENTS.md) before any mathematical or downstream migration work. This first-step policy is documentation and an integration contract only, not workflow activation or certification. If any older instruction conflicts, apply this target at the validated cutover; preserve currently approved behavior before it. Update the release status and machine-readable policy only with reviewed release evidence and verified migration receipts.
