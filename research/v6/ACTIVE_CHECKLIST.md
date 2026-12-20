# Vortex FPL Data active V6 checklist

This is the current tracker for the original V6 plan. The engineering package
and all shared forecast mathematics are centralized in MY-FPL-DATA under
`vortex_math`. Consumers use one reviewed engine commit and one validated
input edition per run. Given the same edition and required inputs, canonical
outputs must agree across consumers. Consumer-specific decisions, presentation,
publishing, eligible official observations, and workflow schedules remain
separate from canonical calculations.

## Original plan and current evidence

| Original workstream | Current verification | Open before activation |
| --- | --- | --- |
| 1. Inventory source and runtime math | Static [source inventory](inventory.json.gz), [duplicates](duplicates.json.gz) and [delta](INTEGRATION_INVENTORY_CHECKPOINT.md) retained. Runtime audit reviewed 73 definitions across nine repos, 43 run records and 409 pinned file/ref records. | Resolve exact WC/FH Drive or fallback notebook selection, website production serving SHA, Agent and separately hosted FPL REP reachability, slot-dependent consumers, and any still-unattributed JS/TS or notebook entry points. Record current exact-head evidence again at each cutover. |
| 2. Identify mathematical gaps | xPts, xMins, xPts/min, goals, CS and FDR implemented. Separate start, 10+/15+ haul, distribution, covariance, and fixture BPS/bonus research APIs exist. | Validate BPS and bonus predictive accuracy and event attribution before activation. Review role/news and availability, DEFCON and joint event coherence, and the contracts for each, where consumers depend on them. |
| 3. Centralize and validate | Core [validation and shadow parity](README.md), [FDR parity](FDR_PARITY.md) on 220 fixtures, [start](START_PROBABILITY.md) and [haul](HAUL_LADDER.md) replays, [points distribution and covariance](POINTS_RISK.md) research, and [fixture BPS/bonus replay](FIXTURE_BONUS.md). | Establish independent timestamped pre-deadline and settled outcome evidence for advanced metrics. Validate first appearances, blanks, doubles, unmatched fixtures, fixture shifts, missing history, cold-start and stale inputs. Validate score expectations, xPts/xMins and start/appearance consistency, marginal calibration, fixture and squad covariance, quantiles, BPS allocation/ties and scope. GW16 provisional data stays separate from the GW15 settled research selection cutoff. |
| 4. Integrate each consumer | Hub draft and local incumbent paths mapped. Website V6 preview is research evidence. FDR mathematical parity done. | Start with standalone FDR on one pinned input edition, reconciling model-only output separately from market and availability adjustments. Compare each consumer in an isolated no-publish replay. Obtain per-consumer acceptance evidence and verify actual scheduled continuity after approved cutover. See the scope below. |
| 5. Retire duplicated/obsolete runtime code | Candidate math deduplication proceeds centrally. Legacy runtime paths still have callers. | Confirm each real caller and artifact has cut over before removing obsolete imports, copies, pinned refs, or fallback branches. Preserve protected historical evidence. No scheduled legacy imports or automatic rollback to V1–V5. |
| 6. Automated checks and release | Research CI exercises FDR, start, haul, distribution, covariance, fixture BPS/bonus, [release policy and edition rehearsal](FDR_RELEASE_REHEARSAL.md), and existing manual/rolling contract checks. The staged FDR reader verified policy, provenance and 220 scheduled fixtures from a frozen draft input. | Wire the verified contract into the actual consumers, enforce independently trusted pins and per-workflow release receipts, and verify three-way producer/consumer/data identity. Required tests must pass on the exact release commits. |

## Capability checkpoints

- [x] xPts, xMins, xPts/min, projected goals and CS candidate math is present. Carry forward archived walk-forward selection and known limitations.
- [x] FDR matched-input numerical parity and continuous-rating validation. Standalone scheduling/cutover is open.
- [x] Single-fixture start candidate retrospective validation. Cold starts, fixture-attributed doubles, and prospective calibration are open.
- [x] 10+/15+ haul candidate retrospective validation. P15 did not change from the previous capped model. Prospective rare-event calibration is open.
- [x] Points PMF masses, candidate haul reconciliation, signed outcomes, feasible-mean reconciliation and PSD covariance contract. Retrospective marginal and pairwise diagnostics are recorded.
- [ ] Validate PMF and covariance prospectively against pre-deadline fixture attribution, per-fixture and double-GW coherence, canonical xPts/xMins, true same-fixture dependence and squad-level aggregate risk. Treat retrospective pair results as exploratory.
- [x] Fixture BPS rank allocation matches 150 settled official award maps, including 46 awarding ties. The pre-deadline-input retrospective bonus candidate improves binary bonus scores; both expected bonus and expected BPS MAE are worse than the historical-rate comparison.
- [ ] Promote BPS/bonus only after prospective timestamped participant, roster, appearance and Opta-event attribution checks, single/double-fixture coverage, fixture-level dependence and predefined nonregression on BPS and bonus point errors. Check same-edition xPts bonus integration and double counting.

## Activation and integration checklist

- [ ] Keep the [main operating policy](https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/main/docs/FPL_DATA_POLICY.md), [engine release policy](https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/main/consumer/engine-policy.json), and [archive safeguards](https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/main/ARCHIVE.md) as release requirements. Store an immutable approved engine and declared forecast edition with checked source hashes, model provenance, season, GW, time/deadline, roster and fixture joins, schema, probability/scoring units, and blank/double/pending coverage.
- [x] Rehearse the shared FDR edition contract against one immutable historical planning archive and configured policy. Confirm stale, wrong-run, wrong-fixture, bad-rating and production-denial cases.
- [ ] Verify approved edition access and exact consumer version. Use read-only credentials scoped to the required repo. Confirm that the same input edition and engine produce identical common fields and that legitimate overrides are explicit scenarios.
- [ ] Test stale, invalid, missing and mismatched inputs. Emit a structured diagnostic for any suppressed sections. Preserve useful unaffected outputs. Do not use silent legacy fallback, guessed values, or automatic legacy rollback. Treat historical editions as historical under the existing policy.
- [ ] For each consumer, capture producer and consumer SHAs, observed workflow run ID and branch, forecast edition and hashes, executed source path, representative numerical and schema comparison, regression, no-publish safety, and actual scheduled receipt after approved switch. Preserve the pre-cutover production schedules, triggers, credentials, destination, privacy and deduplication.
- [ ] Per-consumer release ledger: standalone FDR; Website and planner/chip features; YouTube Day 1, Day 2, Day 3, FPL REP, WC/FH, XG-DEFCON and any live Manual Studio paths; Telegram; Discord; X; Shorts and its upstream FPLVORTEX archive; Vortex Agent and confirmed additional math consumers.
- [ ] Resolve current website refresh failure and reconcile production alias/serving SHA before declaring website scope verified. Keep the V6 preview separate from production evidence.
- [ ] Confirm all eligible production paths and published outputs/receipts after cutover. Advertise the product as Vortex FPL Data and retain internal version metadata for audit.
- [ ] Update release flags only when their corresponding gates pass. Keep historical code and evidence in protected archives. Delete only verified obsolete runtime copies and merged temporary branches.

Existing production source selection and authorization remain governed by main.
This checklist records progress and gates and does not change production configuration.
