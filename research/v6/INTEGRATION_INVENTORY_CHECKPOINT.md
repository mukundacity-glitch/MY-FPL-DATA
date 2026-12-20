# Vortex FPL Data integration inventory refresh (step 1 checkpoint)

For current completion and remaining runtime evidence, see the [active V6 checklist](ACTIVE_CHECKLIST.md).

Owner objective: one approved `vortex_math` package, all shared mathematical capabilities in MY-FPL-DATA; consumers retain their own decisions, presentation and publishing only. No alternative model or silent fallback after verified cutover. This is a read-only inventory checkpoint and not a release authorization.

## Evidence
The existing research inventory indexes 2,453 source units, 11,432 candidate Python functions and nine checkouts of eight repositories (see research/v6/README.md and shadow_validation.json). The attached integration_inventory_delta.json compares actual immutable Git trees against those baseline refs. Across those nine comparison scopes, 51 added/modified source files and one deleted source path were identified. All 51 downloaded blobs matched the local recomputation of Git SHA-1 (including blob header). Python AST parsing inventoried 498 function declarations in 50 files; one changed browser test .cjs is explicitly unparsed. This count includes tests and non-mathematical helpers and is not a count of unique mathematical algorithms. Unchanged blobs were verified by tree identity, not re-executed. The comparison scopes include the candidate hub and draft website; it does not certify the current deployed website or runtime coverage.

## Metric gaps from the candidate implementation

| Capability | Candidate evidence | Release gate |
|---|---|---|
| xPts, xMins, xPts/min | metrics.calculate, _Bank.player and _rates | Recheck complete/blank/pending, manual minutes, double fixtures and all consumers |
| Team goals, CS probability and FDR | metrics._team verifies goals and odds against edition | Standalone FDR fixture-by-fixture parity, probabilities, continuous ratings and colour bands |
| Start probability | player.py exposes appearance_probability and sixty_probability, neither is probability of starting | Recover distinct start target and calibrate pre-deadline forecasts on multiple settled origins |
| Haul probability | No calibrated haul field in candidate public interface | Validate thresholds, distributions and coverage; PR #39 is one-round research only |
| Return distribution and covariance | No calibrated distribution/covariance in candidate public interface | Reconcile marginal expected points and variance; PSD and shared fixture dependence; temporal calibration and uncertainty |
| BPS and bonus | player.py reports a bounded historical bonus-rate expected contribution; research shadow BPS proxy profiles are not a calibrated match bonus distribution | Validate BPS inputs, fixture-wide ties, bonus allocation, player identities and prospective calibration |

## Required sequence
1. Finish source inventory: reconcile all runtime entry points, current main hub and protected site revisions, JS/TS functions and notebook cells (no claim of universal function coverage until audited). Review unchanged baseline findings in the existing inventory. Verify exact formula duplicates and dependencies; do not count every helper as math.
2. Close missing capability contracts; use independently settled pre-deadline, point-in-time data. Do not promote metrics on a single settled round.
3. Centralize qualifying mathematics only inside vortex_math, preserve existing expected-point outputs unless validated improvement is approved, add regression and calibration receipts.
4. Migrate each consuming repository individually, one immutable edition per run, no publication during test.
5. Remove obsolete runtime entry points only after actual scheduled continuity and exact numerical parity/contract verification; no legacy fallback or rollback in approved V6 runtime.
6. Enforce source identity, model policy, dependency restrictions, missing/blank semantics and per-consumer release receipts in CI. No live schedule or publishing permissions changed by this checkpoint.

## Limitations
Direct Git clone from the execution environment failed DNS resolution; local GitHub CLI token is invalid. GitHub connector authenticated with repository push access and verified all fetched blobs. This checkpoint is deliberately not a completed exhaustive inventory or mathematical validation. No production, archive, deployment, credentials or schedules changed.
