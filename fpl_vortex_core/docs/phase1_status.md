# Phase 1 execution status

> Current scope (Dec 9): Phase 1 owns verified shared math plus saved
> narration and presentation settings. Audio generation and full-length
> voice QA are the responsibility of each future consumer repo at run
> time; earlier audio acceptance notes below are historical, not gates.


Only this master-engine branch is in scope. No downstream changes or merges.

See the [current five-checkpoint acceptance matrix](../../reports/phase1_acceptance.md)
and [requested master layout](master_layout.md).


## Dec 9 — BPS live-input parity and challenger decisions

Fresh official settled data reproduced all 2,037 BPS residual inputs against both the pinned Day 3 notebook and its frozen GW15 feature table. This closes the BPS residual input component only. The complete availability and fixture-level feature join, joint bonus simulation from fresh inputs, and full selected V3 release remain unverified. The minutes probability and team shot-volume experiments did not replace existing models. See [verified changes and consumer use limits](../../reports/model_accuracy_iteration.md).

## Stages 1–2: canonical data acceptance and shadow release

**Stage 1 remains open for live selected-model generation.** Independent
validation of the original V3 math on frozen source features is not proof of
fresh upstream feature generation. The Dec 9 live admission verified the
GW15 deadline and 240 scheduled matches with no fixture changes, plus 679
player identities. It refused to admit the old edition because the live feed
differed in 2 prices, 4 status values, and 4 playing-chance values (counts
are per field; a player may be counted in more than one field). The existing
incumbent stays selected; no time stamps were refreshed artificially and
no upcoming gameweek outcome is an engineering gate.
[Official live comparison receipt](../../historical_evidence/phase1_validation/stage12_live_admission.json).

The isolated `ingestion.original_day3_feature_evidence` route now brackets
official bootstrap, fixtures and settled gameweek history with freshness
and consistency checks. Its 13 shared role/availability/DEFCON functions
match the pinned original source syntax trees. It never runs the
production notebook. The result is evidence about player roles and recent
official minutes/defensive contributions, not a Day 3 V3 forecast. Building
the live V3 team priors/context, player rates, bonus-point features, and
Phase 10 feature joins remains separate from this input capture.


**Stage 2's local shadow rehearsal passed; no live release.** The
`fpl_vortex_core.publishing.shadow_release` module has local `select`,
`inspect`, and `rollback` operations. It requires the expected season,
gameweek, assessment time and shared-contract SHA-256. Updates compare the
expected pointer digest under a lock, then atomically switch the complete
file. Reads check schema, package identity, checksums, typed Parquet
read-back, original forecast/roster age (12 hours by default, at most 24),
and the pre-deadline window. The rollback target must pass the same checks;
a failed read never silently falls back. Artifacts are kept by digest; the
pointer and test bundles are local and are never production artifacts.

The [historical shadow receipt](../../historical_evidence/phase1_validation/canonical_shadow_release_rehearsal.json)
records a switch between two actual GW15 bundles and a verified rollback,
with 3,395 player-fixture, 679 player-gameweek, 1,358 player-horizon,
480 team-fixture and 100 team-horizon rows. A separate automated real-bundle
test covers an interruption before replace, concurrent compare-and-swap,
a corrupted Parquet file, an unsafe identity, a stale rollback and target
mismatches. The receipt uses the original historical assessment clock, not
the clock for announcing a current forecast. It does not turn the archived
package into current data.

The generic six-gameweek Wildcard decision receipt also round-trips through
typed JSON/Parquet: six weekly plans and 90 player-role rows. It is a
validated research scenario, not personalized transfer or chip advice.
Full decision release remains gated by current forecasts and the appropriate
manager-state evidence.


## Wildcard: configurable 1–10 gameweeks and budget

The Day 1 Wildcard bridge jointly selects a fixed legal 15-player squad and
optimizes a starting XI and captain for every requested gameweek, then picks
a vice-captain from each XI.
Pass a list of consecutive official gameweeks (e.g. `range(15, 25)`) and the
manager's **actual spendable budget** in £0.1m units (`budget_tenths=1049` for
£104.9m). There is no £100m/£102m or £104.9m software cap. The research run
prices every player at the roster snapshot's current listed price; it does
not convert a displayed team valuation into bank plus liquidation proceeds
or adjust prices for retained players.

The six-week call still executes the unmodified, SHA-pinned incumbent. Other
horizons use the derived solver with weights 1.00, 0.94, …, 0.46 and the same
legality constraints, eligibility filters and 6% reserve-availability proxy.
The bridge validates the roster, official fixture identities and a
single consistent pre-deadline forecast edition across the whole window.
Unknown projections are not filled from shorter-horizon projections.
This plans weekly selection within one squad, not future transfers.

A ten-week GW15–24 research replay at £104.9m checked 100 fixtures and
returned a legal £100.6m squad (bank £4.3m), totaling 557.66 unweighted
captain-adjusted projected XI points. An independent calculation from the
archived fixture rows enumerated all 550 legal XIs per week for that squad
and confirmed each weekly score. The MILP gap was zero within its 218-player
shortlist, not a claim about all 479 eligible players. See the
[replay receipt](../../historical_evidence/phase1_validation/wildcard_ten_gameweek_replay.json).
This uses Dec 7 archived forecasts and the Dec 9 roster, not a fresh forecast
or personal team advice. No downstream workflow or other repository changed.

- Preserve original brand gold #CDA228, green #84D21C, cyan #14BFD1 and source-derived voice profiles.
- All new landscape productions must be native 3840x2160, constant 40 FPS, full-screen with no upscaled lower-resolution canvas, crop-to-fit or artificial framing. Vertical Shorts remain separate. These are locked requirements, not verified render output.
- The independent archive's status records 140 completed fixtures through GW14. This is historical outcome coverage, not evidence of historic availability.
- Copied five byte-identical prospective forecast/outcome pairs for GW10–14 from the existing website archive. Raw gzip CRC and recorded forecast/outcome identities and timestamps were inspected. Current sample misses 884 player predictions. Preserve nulls.
- Archived Vortex and contemporaneous official epNext compared on the same 2,484 player/gameweek observations; two revisions separately reported. Results are preliminary and nonpromotable. No real team, player-candidate walk-forward, or decision benchmark completed.
- Offline reproduction: PYTHONPATH=fpl_vortex_core/src python -m fpl_vortex_core.benchmark.archived_player --root .
- Run regression suite: PYTHONPATH=fpl_vortex_core/src python -m unittest discover -s fpl_vortex_core/tests -v
- Outstanding: original-source archive and executable adapters (FDR, Day1/2/3, WC-FH, TS), independently verified point-in-time history and official outcomes; all benchmark gates and horizons; frozen candidate thresholds; JSON/Parquet publisher; fresh audio/alignment, graphic library and end-to-end validation.
- Production release remains disabled. No downstream activation until Phase 1 acceptance.

## Additional progress
- Original Day 1 script and selected FDR/Day 2/Day 3/WC-FH mathematical sources archived by matching Git blob identity; notebook archive still partial.
- Team/player/decision thresholds preregistered for unseen benchmark data. No family promoted.
- Atomic JSON shadow exporter and eight locally passing synthetic publisher tests. No production pointer and no Parquet exporter yet.
- Raw FDR challenger adapter and six locally passing synthetic contract tests; actual NumPy/SciPy archived-model integration and point-in-time performance not yet verified. See fdr_shadow_status.md. Archived 130-fixture reconstructed report failed challenger selection; zero actual prospective scored fixtures in that report. Do not promote.
- Install optional FDR dependencies with `python -m pip install -e 'fpl_vortex_core[fdr]'` and execute from the repository root. This does not alter existing production jobs.
- Only MY-FPL-DATA is writable; all other repositories read-only. Stop before Day 1 (Phase 03); do not declare Phase 1 or 02 complete until the acceptance evidence is available.

## Checklist 07 — release policy hardening
- The standalone pre-deadline guard now requires a nonempty trusted roster of individually fresh point-in-time current sources. A fresh wrapper cannot hide a stale source. Empty source limits fail closed until ingestion is verified and configured. Legacy training sources are separate.
- Render verification now hashes actual nonempty regular-file bytes, rejects symlinks, future-dated receipts, cached origins and mismatched run/snapshot identity. Actual audio/video QA is separate.
- 25 local targeted tests passed (6 existing, 10 current-source, 9 media byte tests). Tests use synthetic inputs; the existing release test was run using the relevant settings subset. The full production path is not integrated, and live/incomplete gameweek review needs its separate contract. Do not activate production or mark end-to-end enforcement complete.

- Added separate live/incomplete-GW admission; verifies exact trusted fixture coverage, review times, result status, and completed-vs-remaining flags; all 12 new synthetic review tests passed (37 targeted tests total). Standalone policy implementation complete; real ingestion source roster, schedule and end-to-end release wiring remain validation dependencies under items 10 and 18. No production activation.

## Checklist 08 — registered legacy mathematical sources
- All three original notebooks (79 code cells) retrieved, original SHA-256 verified against provider metadata, archived with outputs/metadata stripped and six standalone legacy PNGs redacted; sanitized file hashes verified against local bytes. Original notebooks unchanged.
- Original Day 1, FDR incumbent and challenger, WC-FH, DEFCON, local mathematical/ingestion sources, and current website TypeScript candidates now archived with pinned source receipts. Archived source families are reference-only, never a production fallback.
- Archive index covers 130 files; seven local integrity regression tests passed. Full-tree index checked against GitHub. Executable dependency closure and old website revision mapping are explicitly not certified and belong to item 09 and model validation.

## Checklist 09 — adapter checkpoint (partial)
- Official archived ep_next comparator now requires checksum-valid original/point-in-time evidence, a target deadline and gameweek, pre-deadline chronology, unique player identities and finite values; missing predictions remain excluded, never imputed.
- Walk-forward harness rejects evidence explicitly targeting a different fold deadline before any prediction or settlement. Equivalent timezone offsets are admitted.
- Eleven targeted local synthetic tests passed; all four changed source/test Git blob identities matched the tested bytes. Full repository suite and actual historical integration have not been rerun in this session.
- Commits: 955f0eb76ce36fbb4272846030f49254eb87a0e1, e2bc4c60efe4d8256482a2a9b4c7b9e5c776245d, e7eaf456d5098418644a1b026c02ba7a4e6c152e, e164516cba1a90aa16e64f3cba1488bea7a1434f.
- Next: executable source adapters for Day 1/2/3, WC-FH, website TypeScript and actual archived FDR integration; verify source dependency closure and point-in-time input parity. Do not promote a model or activate downstream production. Checklist 09 remains incomplete.

## Independent acceptance checkpoint — 2026-12-08

**Phase 1 remains blocked. Phase 2 and production remain off.** This checkpoint
adds offline research tools, not production math, workflow, data refresh,
graphics or publishing changes. Original notebooks, archives and outputs remain
intact. The numerical evidence does not meet the preregistered promotion gates.

| # | Checkpoint | Verified at this checkpoint |
|---|---|---|
| 01 | Core architecture | In place, isolated from all production jobs. |
| 02 | Candidate registry | Original source families inventoried. Registry status is not proof of executable parity. |
| 03 | Day 2 audit | Original notebook identity and relevant formula locations recorded. The existing wrapper is only the editorial case score. |
| 04 | WC/FH voice settings | Extracted from the pinned production source; no voice substitution. Actual model audio QA is tracked separately in 16. |
| 05 | Color and typography | Versioned tokens with contrast tests; one 4K proof rendered. No rollout. |
| 06 | Canonical schema | Corrected reproducible false acceptances: inconsistent fixture/team joins, duplicates, impossible quantiles, partial W/D/L and incorrect double-GW sums. |
| 07 | No stale output | Pre-deadline and live policies tested offline. Corrected timestamp ordering, tied conflicting observations and fold selection. Trusted production source roster and release wiring are still pending. |
| 08 | Legacy source archive | Original source identities and read-only reference handling retained. No edits or deletions to the archives. |
| 09 | Executable adapters | The archived raw FDR math ran on 140 outcomes and returned 20 sides for ten actual GW15 fixtures. Archived WC/FH MILP and legal starting-XI optimizer ran against real GW15 xPts, returning a 15-player £99.0m benchmark squad; an independent exhaustive lineup calculation matched. FDR used current-season results only (no xG or prior-season history); the archived optimizer identifies all 20 teams as absent from prior-season history. These are offline smoke tests, not production notebook parity. Full Day 1/2/3, full WC/FH and TypeScript parity is unproven. |
| 10 | Independent historical data | Verified the pinned GW14 settlement archive, split observation and event times, and matched the five pre-deadline player/outcome pairs. A current settled history is not a pre-deadline feature history for earlier folds. |
| 11 | Team/FDR backtest | One real GW14 paired week: 9 of 10 fixtures/18 team sides scoreable. We excluded one fixture whose kickoff changed. Challenger clean-sheet log loss 0.67768 vs incumbent 0.71613, Brier 0.23571 vs 0.24746, goals RMSE 1.12411 vs 1.19104. No ranking or promotion from one week. |
| 12 | Player backtest | Independently recomputed all five existing matched weeks from the raw Git-verified inputs. 2,484 of 3,368 player-GWs matched; 884 missing predictions not imputed. Goalkeepers regressed for both archived model revisions and forwards regressed for the latest revision. The revisions were not pooled for promotion. There are 5/3/1/0/0 settled forecast origins at 1/3/5/6/8 GWs respectively; the longer-horizon diagnostics have no equal-horizon official comparator. |
| 13 | Decision backtest | A legal squad smoke test does not measure transfer gains. Eligible archived same-starting-squad/bench/budget/free-transfer/chip decisions and outcomes for all horizons were not found. No slate of fabricated decisions or hits. |
| 14 | Model selection | Blocked: no candidate proved every preregistered gate. Each horizon needs at least ten independent gameweeks, other minimum sample counts and paired uncertainty. Multiple forecasts for one gameweek are not additional folds. |
| 15 | JSON/Parquet shadow export | Atomic local export implemented with typed nullable tables, explicit hashes and decoded JSON/Parquet equivalence. Verified concurrent identical exports, corruption and interruption recovery. No production pointer, external release or live validated canonical forecast. Bundle identity is the actual content digest, not the logical snapshot ID; a future release must bind this digest through render and delivery. |
| 16 | Fresh audio and alignment | Implemented and ran PCM evidence checks against an actual WAV: exact sample positions after silence-only edits; speech/cue cuts rejected. No actual new production-profile narration, acoustic acceptance or integrated audio/video parity claimed. |
| 17 | New graphic library | One fresh, native 3840×2160 FDR research board rendered with original branding and 59 nonoverlapping text bounds. Only a shadow reference; the full universal library and editorial acceptance remain open. |
| 18 | End-to-end validation | Offline source→FDR→fresh graphic and a one-second native 4K 40-fps clip decoded, without narration or publication. A fully validated production-like pipeline and both release gates are still open. Existing workflow files and consumers are unchanged. |

The approved for-promotion datasets are **not** proven merely by updating code
or by finding multiple same-week snapshots. To continue the release, establish
authenticated pre-deadline inputs/forecasts and official final outcomes for each
family and horizon, confirm candidate revision and season parity, then rerun
the fixed gates on matched unseen folds. Do not lower the thresholds to fit the
available data.

### Reproduction (offline)

From the repository root, install the relevant extras
(`python -m pip install -e 'fpl_vortex_core[fdr,parquet,media]'`) and run:

```sh
PYTHONPATH=fpl_vortex_core/src python -m unittest discover -s fpl_vortex_core/tests -v
PYTHONPATH=fpl_vortex_core/src python -m fpl_vortex_core.benchmark.archived_player --root .
PYTHONPATH=fpl_vortex_core/src python -m fpl_vortex_core.shadow --help
```

The pinned GW15 archive SHA-256 is
`4a18831a1d109ef92b549223c6ef0f06776fa1d0d45b56460041104096d4b707`.
Use it with the offline `shadow fdr` or `shadow wc-fh` commands and the
exact archived bytes; the rolling production archive may advance. The GW14
report is `historical_evidence/fdr_gw14_paired_score.json`. The original
paired forecast lives on authorized read-only Drive; the scorer uses a pinned
hash and never uploads it. The independently recomputed player metrics are in
`historical_evidence/website_forecasts/independent_audit.json`.

## Follow-through: historical team replay and real-data package

- Recovered byte-verified pre-deadline schedules for GW4–14 and separately
  versioned completed-match xG/score inputs from earlier rounds. Every used
  Git commit, file and blob identity is in
  `historical_evidence/core_replay/source_manifest.json`. These are third-party
  historical feature snapshots, not original Vortex forecast outputs.
- Replayed the frozen raw FDR model without fitting on the target or later
  outcomes. Each deadline was read from its own pre-deadline Git capture;
  team IDs are pinned to the earliest fold. Required at least three available
  training rounds. The expanding
  home/away league-mean Poisson comparator saw the exact same eligible history.
  Joined final outcomes only to score, using the separately SHA-pinned FPL
  settlement snapshot. One rescheduled fixture was excluded, leaving 109
  fixtures/11 rounds. Raw FDR goals RMSE 1.17904 vs 1.18990; clean-sheet log loss
  0.60207 vs 0.59956 and Brier 0.20454 vs 0.20384 (lower is better). The paired
  gameweek-block 95% interval for log-loss gain includes zero. When limited to
  schedule captures within 48 hours of the deadline (59 matches/six rounds),
  raw FDR also lost on goal RMSE. This does not displace the existing incumbent;
  the comparator is deliberately simple and the original prospective incumbent
  comparison remains one gameweek. A separate reviewer verified the 36 Git blob
  identities and reproduced the metrics with an independent NumPy calculation.
- Passed the real GW15 team-to-canonical-bundle test: 10 fixtures and 20 team
  predictions from the pinned production archive copy went through the schema,
  nullable typed Parquet, canonical JSON, content digests and read-back equality.
  The package is explicitly historical research; player and decision tables
  stay empty rather than inventing missing distributions. The short-lived
  verifier explicitly closes sequential Parquet readers, and CLI tests require
  a clean process exit as well as a correct receipt. This improves 15/18,
  but does not complete live release integration or narrated media.
- Still blocked: complete executable parity, valid player and decision
  benchmarks across the 1/3/5/6/8-gameweek horizons, a candidate meeting the
  preregistered gates, and native narration and end-to-end acceptance. No
  production or Phase 2 switch was enabled.

Replay the same result with independently downloaded CSV bytes (Git file
path as listed, pinned at the listed ref; put them in a local directory under
their manifest key plus `.csv`). Provide the pinned official archive, not a
newer rolling copy:

```sh
PYTHONPATH=fpl_vortex_core/src python -m fpl_vortex_core.benchmark.core_replay \
  --source-dir LOCAL_REPLAY_INPUTS --official PINNED_FPL_SETTLEMENT.json.gz
PYTHONPATH=fpl_vortex_core/src python -m fpl_vortex_core.shadow team-bundle \
  --archive PINNED_FPL_SETTLEMENT.json.gz \
  --sha256 4a18831a1d109ef92b549223c6ef0f06776fa1d0d45b56460041104096d4b707 \
  --output LOCAL_SHADOW_OUTPUT
```

## Follow-through: private narration and transfer scoring

- Checkpoint 13: a local, one-gameweek, chip-free paired transfer scorer compares
  actions from the same hashed squad/market/bank/free-transfer state, requires
  independently pinned digests and capture times for both plans and outcomes,
  rejects late picks and missing results, and scores transfer hits, legal bench
  substitutes and captain fallback. Unit tests include synthetic edge cases and
  a synthetic shared manager state scored against actual pinned GW14 FPL
  settlements. This is **not** a benchmark of the original transfer policies.
  Authenticated archived starting states and plans, matched by horizon, are
  still required, as are complete chip and multi-gameweek policy evaluations.
  Rules reference:
  https://www.premierleague.com/en/news/4661029/fpl-rules-copilot
- Checkpoints 16/18: with explicit permission, generated one non-private,
  15-word sample using the exact configured en-GB-RyanNeural default and
  animated profiles. The 7.400-second default and 6.825-second animated
  private technical videos rendered at native 3840×2160 and 40 fps, decoded
  completely, carried audio at 48 kHz stereo, and preserved two timed
  subtitle cues each. Measured true peaks were −7.3 and −7.1 dBTP, no clipping.
- Local Whisper base.en matched all 15 words in both clips. Tiny.en returned
  one different word in the animated take. Median provider-vs-ASR word-onset
  difference was about 0.10 seconds; the largest measured word-boundary
  difference was about 0.47 seconds. This is not pronunciation sign-off or
  frame-accurate forced alignment. Only checksums and measurements are
  archived here (`historical_evidence/media_pilot/ryan_private_evidence.json`);
  no media binaries or credentials are committed.
- The clips are short technical pilots, not full episode parity, and do not
  satisfy all Phase 1 release criteria. Phase 2 was not started.

## Follow-through: shared foundation and multi-gameweek FDR

MY-FPL-DATA remains the common source for versioned mathematics, season rules,
forecast shapes, brand colors, typography and narration. The shadow contract
commits these components to one SHA-256 identity. Building the contract never
switches existing consumers or publishes data.

- The FDR planner fits the existing archived formula once per verified
  pre-deadline archive. It produces fixture-weighted 1/3/5/6/8-gameweek club
  rollups, preserves doubles and blanks, and marks unassigned or pending
  fixtures instead of supplying guessed dates or zeros. Live-shadow mode
  rejects missing or over-12-hour-old source data; historical testing
  requires a separate explicit mode.
- Verified the archived GW15–22 schedule: 80 known fixtures, 160 team-fixture
  forecasts and 100 team-horizon rows. The planner records the shared-contract
  digest so the same version of math, scoring and graphics can be checked
  before a downstream consumer is enabled.
- Tested a new, research-only 50/50 blend of the original score distribution
  with a venue-average distribution. Mixing the entire score grid preserves
  win/draw/loss, expected goals and clean-sheet consistency. On the prior
  109-match diagnostic set, it reduced clean-sheet loss relative to the raw
  challenger (0.60015 vs 0.60207) but did not beat the simple venue baseline
  (0.59956); goal RMSE also worsened relative to the raw challenger. No
  production models or math settings were replaced. See
  `historical_evidence/fdr_planner/shadow_receipt.json`.
- These are Phase 1 building blocks, not full-model acceptance. Authenticated
  model parity, player and paired transfer benchmarks, full coverage of the
  release metrics and native complete media remain open. Phase 2 stays off.

From the repository root:

```sh
PYTHONPATH=fpl_vortex_core/src python -m fpl_vortex_core.shadow shared-contract
PYTHONPATH=fpl_vortex_core/src python -m fpl_vortex_core.adapters.fdr_planner \
  --archive PATH --sha256 SHA256_FROM_PINNED_ARCHIVE_STATUS
```

## Revised Phase 1: engineering and accuracy are separate

The engine is built and tested against completed seasons/gameweeks and archived
pre-deadline inputs wherever those inputs are available. It does not need an
unplayed match to finish engineering work. An upcoming gameweek is useful to
exercise the live capture and collect more independent evidence; it is not an
engineering prerequisite. Production math remains the incumbent until a
challenger earns promotion; no weak research result blocks unrelated engineering.

### Verified at this checkpoint

- A unified, isolated 2026/27 fixture-scoring contract matched all credited
  components and totals for **9,267 player-fixture rows and 140 fixtures in
  GW1–14**. It uses events already credited by FPL and supplied bonus points;
  it does not invent an Opta or bonus-point allocation engine.
- The source-hash-pinned website adapter reproduced **28,848 original minutes
  distributions** across GW12–14 with zero mismatches. The actual original
  website xPts kernel also ran on live, pre-deadline official GW15 inputs,
  including valid signed BPS, producing **679 player mean forecasts** with a
  matched official comparator where available. Those means round-tripped in
  JSON and typed Parquet; they are not simulated points distributions or
  full website ingestion parity.
- The isolated Day 2 one-gameweek projection kernel was checked against the
  archived notebook source and independent arithmetic. Its double-gameweek
  guard refuses the ambiguous legacy overwrite instead of relabelling it.
  Full production notebook execution was not changed.
- The official team refresh ran immediately, pinned a prospective GW15 FDR
  edition and a separate unpromoted challenger, and read back the canonical
  team JSON and five-horizon Parquet bundle. A timer does not change the
  source clock or regenerate prior editions after the deadline.
- The new accuracy scorer reproduced the independent original GW14 FDR paired
  replay (nine comparable fixtures; one kickoff changed) and computes goal,
  clean-sheet and W/D/L errors. The player evaluator scores immutable estimates
  against official settled event points and minutes, pairing only rows with
  a known pre-deadline comparator. Both are idempotent; unsettled rounds are
  skipped, not treated as zero.
- The existing shared math, scoring, graphics and narration contract now
  also identifies these source and export components. The prior private 4K
  Ryan pilots and locked brand tokens remain valid. No production workflows,
  releases, or other repositories have been changed.

### Run the engineering loop without waiting

From the repo root, install the core numerical, media and Parquet extras and
use a supported Node release (22.15+ or 24+) for the original TypeScript math.

```sh
PYTHONPATH=fpl_vortex_core/src python -m fpl_vortex_core.benchmark.fdr_cycle \
  --ledger LOCAL_TEAM_LEDGER --bundles LOCAL_CANONICAL_BUNDLES --benchmark-blend
PYTHONPATH=fpl_vortex_core/src python -m fpl_vortex_core.benchmark.player_cycle \
  --ledger LOCAL_PLAYER_LEDGER
```

Each cycle freezes the first eligible edition for a gameweek, confirms inputs
are pre-deadline, preserves content identities, and scores past frozen editions
only once the official round is final. Team horizons score when the last
round in that horizon settles. The approved production formula is never
automatically replaced. Model evaluation is continuous, not a condition
for declaring a finished engineering component. All cycle outputs are shadow.

### Still outstanding in Phase 1 engineering

1. Complete source-level and native parity for the full Day 1, Day 3, WC-FH
   and Day 2 workflows, not just the isolated kernels. Verify real integration
   and resolve any known legacy inconsistencies without changing production.
2. Complete canonical player distributions and the decision tables, including
   legal transfer/chip scenarios across supported horizons. The new xPts
   sidecar intentionally contains means only; the current transfer scorer
   intentionally covers one fixed, chip-free batch.
3. Complete full-length animated graphics and narration, and verify the
   combined pipeline with a representative full-length data-to-media run.
4. Keep historical backtesting and automatic accuracy review running as data
   permits. Do not promote an alternative without independent matched evidence.
   Missing genuinely dated inputs or first-choice plans limit validation
   findings; they are not a reason to pause building adapters or media.

## 2026-12-09 — Phase 1 engineering checkpoint

This section supersedes older status statements above where they conflict.
Engineering (Gate A) is open for the specific integration gaps below. Model
promotion (Gate B) is separate: retain incumbents; research results do not
alter formulas or block engineering. Downstream migration (Gate C) is locked.
The December 16 shadow refresh is an ordinary scheduled check, not an
engineering deadline. No existing workflow or source repository was modified.

| # | Current result | Still needed for closure |
|---|---|---|
| 01 | Shadow architecture and shared versioned component digest. | Final integrated acceptance. |
| 02 | Preserved candidate registry and original formulas. | Cross-check full consumer model coverage. |
| 03 | Day 2 notebook phases mapped to isolated implementations. | Full notebook/source orchestration parity. |
| 04 | Pinned exact WC/FH Ryan profiles and prior short private pilots. | Full-length voice is not authorized for this test. |
| 05 | Shared design tokens verified in native 4K motion. | Exercise the same system across all templates and vertical layouts. |
| 06 | Strict team/player contract and persisted JSON/Parquet verification. | Finish complete player and decision export joins. |
| 07 | Both real shadow entries use strict release-independent feed admission: per-source time, paired skew, one complete official round-robin schedule, exact next deadline and persisted settlement replay. | Connect the same end-to-end proof through the remaining source adapters. |
| 08 | Pinned original notebooks/scripts kept read-only; byte and AST comparisons used against exact originals. | Recover dependencies still missing access or original identity. |
| 09A | Original Day 1 fixture xPts, seeded 1,600-draw returns, minutes distributions, captain/lineup and a same-position 1/3/5-GW free transfer are executable; original and independent oracles passed. | Validate the full upstream player features/goal-allocation data and production parity. |
| 09B | Original xMins/xPts, differential/ownership rankings, all seven exposure outputs and 240 venue-specific fixture-quality comparisons are verified. | The separate standalone FSE identity and full enriched input construction are unverified; do not relabel the fixture-quality measure as FSE. |
| 09C | Original Day 3 minutes, bonus ranks, legal XI and Dixon–Coles fixture calculations passed parity, including 260 archived intensity pairs. | Complete input-to-output player V2.7 simulation and Day 3 Decision V3.3 multiweek transfers/chips. |
| 09D | Original notebook XI/captain stage verified on the real GW15 research draft, and exact Wildcard acquisition MILP exercised for six weeks on a controlled case. | Real multiweek incumbent acquisition inputs, full original Free Hit acquisition and chip timing. |
| 09E | Original TypeScript xMins/xPts kernel runs on 679 real upcoming-GW inputs; 28,848 historical minute distributions verified. | Full cross-language website strategy, advanced simulation and data ingestion parity. |
| 09F | Existing strength, scoring grid and 1/3/5/6/8-GW FDR horizons run on real inputs. Challenger stays separate. | Full calibrated production incumbent parity including original feeds and odds/fallback inputs. |
| 09G | Original Shorts observed xG/xA and DEFCON report matched 260 numerical club metrics and all top-three contributor lists on 679 players/20 clubs. | Separately pinned YouTube forecast notebook returned not found through both authorized routes; exact upstream forecast/uncertainty parity not claimed. |
| 10 | Normalized five typed settlement tables: 140 fixtures, 9,267 player-gameweeks and 9,267 player-fixtures. Independent totals: 12,796 points and 275,277 minutes. Archive coverage and retrospective player dimension timing are explicit. | More seasons, auditable historic prices/ownership/availability and versioned pre-deadline feature history. Outcomes are not forecast inputs. |
| 11 | Existing 109-fixture team replay and verified official fixture outcomes; actual GW15 forecast rerun. | More genuine archived incumbent-vs-candidate paired origins and longer-horizon coverage. |
| 12 | Real GW15 mean forecasts and preserved historical player benchmarks, plus original distributions on prepared Day 1 fixtures. | Complete live feature-to-probability outputs and multi-horizon coverage; no accuracy claim from unsettled forecasts. |
| 13 | Existing one-deadline paired scorer, verified original lineup logic and six-week controlled Wildcard solver; one real one-week shadow draft. | Fully legal multiweek captain, transfer and chip replay using authenticated same-squad starting states and real point-in-time inputs. |
| 14 | Retain incumbent; no challenger promoted. | Promotion remains independent and waits only for adequate matched evidence. |
| 15 | Real team/horizon and player-mean JSON/Parquet, newly verified five settlement tables and one 15-player research decision sidecar. | Full canonical player distributions and multiweek transfer/chip tables; the one-round sidecar deliberately emits null recommendations. |
| 16 | Existing short private Ryan pilots only. | Full-length fresh voice, pronunciation and scene synchronization remain unverified. No full script sent to Microsoft. |
| 17 | Real fixture-driven 60-second native 4K/40-fps animation, 2,400 decoded frames, 160 bounds and 20 decoded movement checks. | Extend visuals to every requested consumer template, with editorial acceptance. |
| 18 | Verified source and native media technical paths, not a fully narrated end-to-end run. | Connect all incumbent output, narration, scenes and failure recovery through a full episode. |
| 19 | Existing isolated team/player shadow refresh and outcome evaluation exercised manually against real feeds; corruption and immutability checks tested. | First scheduled execution not yet observed; no live publishing. |
| 20 | Independent formula, raw-outcome and technical checks recorded in this report and the accompanying receipts. | Final whole-engine acceptance audit after remaining Gate A gaps close. |

Reproduce offline checks from the repository root with the
`fpl_vortex_core[incumbent,parquet,media]` extras and a compatible Node runtime.
Set `FPL_CORE_REPLAY_SOURCES` to the directory containing the 36 files pinned in
`historical_evidence/core_replay/source_manifest.json` to include the full team replay.

```sh
PYTHONPATH=fpl_vortex_core/src python -m unittest discover -s fpl_vortex_core/tests -v
PYTHONPATH=fpl_vortex_core/src python -m unittest discover -s tests -v
PYTHONPATH=fpl_vortex_core/src python -m unittest discover -s independent_data -v
PYTHONPATH=fpl_vortex_core/src python -m fpl_vortex_core.publishing.settlement_bundle \
  --source independent_data/archive/latest.json.gz \
  --source-sha256 4a18831a1d109ef92b549223c6ef0f06776fa1d0d45b56460041104096d4b707 \
  --output LOCAL_RESEARCH_EXPORTS
PYTHONPATH=fpl_vortex_core/src python -m fpl_vortex_core.publishing.decision_shadow \
  --source independent_data/archive/latest.json.gz \
  --source-sha256 4a18831a1d109ef92b549223c6ef0f06776fa1d0d45b56460041104096d4b707 \
  --output LOCAL_RESEARCH_EXPORTS
```

The recorded prior branch checkpoint is `806ad41e36015b81111ba90c34dec75a69d59946`.
The new changes are limited to the Phase 1 package, additive evidence and tests.
There are no deleted files, changes to GitHub workflow files, downstream writes,
or migrations.

Latest complete offline test run: **252 passing**, comprising 207 core, 39
existing repository and six existing independent-data tests; no skips. Python
3.12 and PyArrow 19.0.1. The core historical replay used all 36 checksum-pinned
fixtures/features files. Tests exercised previously failing source admission
and corrupted-score rejection. The Day 1, Day 2, Day 3, WC/FH and xG/DEFCON
results above are checks against their explicitly identified references,
not assertions that a downstream job has migrated.

### Shared math/data priority and authentic V3 package

Voice, graphics and publishing are not active work for the current
math/data request. See [the shared math/data contract](shared_math_contract.md)
for reproducible reads, maturity labels, exact component identities and what
future consumers must verify before use.

A checksum-pinned original V3 research package from December 8 was recovered
read-only. Its forecast is before the verified GW15 deadline. Normalized and
cross-checked **3,395 player-fixture forecasts over GW15–19**, **679 GW15 player
totals** and **1,358 player horizon rows** (three and five gameweeks). All three
JSON/Parquet tables round-tripped and their source hashes and export counts
are in `historical_evidence/phase1_validation/day1_v3_export_receipt.json`.
Its original forecast quantiles are distinct from analytical xPts, and
unavailable multiweek distributions remain null. This is the original V3
archive, not a new prospective model run or proof that the full V3 pipeline
can yet regenerate the batch. Do not conflate it with the older independently
verified Day 1 kernel.

The exact Free Hit acquisition from the pinned WC/FH notebook also executed
on 679 real archived GW15 website-model projections: legal £99.3m draft,
4-4-2, captain-adjusted 59.68 xPts, solver gap approximately 0.000595. It did not
assume press-conference verification. Provenance differs from the notebook's
original forecast producer; full origin-to-optimizer parity is not claimed.

The same season-specific authority now applies captain and vice substitution
multipliers, Triple Captain, Bench Boost and points deductions. The existing
paired transfer evaluator uses it without changing its legal-substitution
selection. Chip availability and transfer rollover remain manager-state
inputs, not guessed from final player totals.

Math/data follow-through: **259 passing** (214 core, 39 existing repository,
six existing independent-data tests; no skips, including the authorized V3
archive and original FDR replay files). The raw source distributions stay in
the read-only archive. This branch contains the code and verified receipts,
not private manager records. The read-only consumer API verifies both formats
against the intended immutable content digest.

### Unified math and broader historical evidence

- The first single selected engine is `fpl_vortex_core.master`, profile
  `vortex-master-shadow-v1`. It joins **one original Day 3 V3 forecast
  generation** across the team and player stages; the independent 2026/27
  roster and schedule were already captured before that forecast. It rejects
  mixed generations, model identities, future outcomes and corrupted exports.
  The selected original WC/FH acquisition uses only the selected V3 player
  projections. The generic, non-personal Free Hit draft was £100.0m in a
  3-4-3, 66.6110 captain-adjusted xPts. A separate exhaustive search checked
  550 legal XIs in that selected squad; it does not establish global squad
  optimality or live predictive accuracy. Read-back verified 3,395 player
  fixture rows, 679 player-GW rows, 1,358 player horizon rows, 480 team-fixture
  sides and 100 team horizon rows in JSON and typed Parquet.
- Independently replayed all 3,395 original Day 3 V3 player return distributions
  using the pinned kernel, original inputs, 1,600 draws per fixture and the
  recovered current-season role-history path, matching every compared field.
  The archived Dec 7 Day 1 V2.2 package is **separate**: all 15,264 ready goal/assist allocations,
  analytical xPts and fixture distributions reproduced using the separately
  pinned two-season role-history path. The other 1,032 rows were explicitly
  blocked by the original source and were not filled. This does not
  prove every upstream data collector or forecast-builder stage can run live.
- Internal-source audit rehashed 130 files (121 unique, nine duplicate pairs)
  without copying known duplicates. See the internal math inventory for any
  remaining gaps. Website chip scheduling matched the pinned TypeScript; the
  workbench is not a measured multiweek manager-decision backtest.
- The licensed OpenFootball outcome archive contains **3,800 actual Premier
  League results over ten completed seasons, 2016/17–2025/26**, and 34 club
  identities. It can materialize an offline SQLite warehouse with provenance.
  It's team results only, not a ten-season FPL player feature dataset. Weights
  fit on 2022/23–2023/24 after six earlier seasons; the 760 held-out fixtures
  in 2024/25–2025/26 gave W/D/L log loss **1.05182** for the selected blend,
  **1.05679** for simple team Poisson and **1.08090** for venue/league Poisson.
  Validation selected zero Dixon–Coles correction. This compares research
  baselines, not unobserved ten-season Vortex/FPL Review/OpenFPL predictions.
  No challenger was promoted.
- On the separate 11-gameweek internal FDR replay, the chronological fit/
  embargo/holdout check did not beat the better venue comparator. The
  pre-registered player/decision promotion criteria are unchanged. See the
  external method and rights audits: licensing alone does not unlock matched,
  leakage-free player histories. FPL Review's public methodology was reviewed,
  with no proprietary source or data copied.
- The shared brand palette and exact Ryan voice profiles remain pinned. The
  available short private Ryan pilots, graphics and 60-second native 4K
  animation are approval samples, not full narrated acceptance. The existing
  team/player refresh and accuracy check remains isolated; no publication,
  downstream migration or other repository change is enabled.

Remaining engineering: reproducible live feature ingestion and model generation
for the entire selected profile, exact parity on the remaining consumer
kernels and original manager/chip inputs, wider authorized player history and
seasonal scoring contracts, and full-length narrated end-to-end validation.
Statistical challenger promotion is separate from this list; the shared
engine does not wait for a challenger to win or for the next gameweek.

Acceptance test run: **277 passing** (232 shared-core, 39 original repository,
six independent-data tests). This includes the actual authorized V3 source
folder, the 36 pinned historical replay inputs, the verified ten-season
warehouse database, no-same-day-outcome leakage, corrupted file rejection
and the selected Master Engine’s JSON/Parquet consumer read-back. In
addition, the full V2.2 and V3 numerical replays were executed independently
against their actual source receipts. The Branch-only changes neither add
nor enable a publishing workflow.

### Official gameweek check, live research path and media integration (Dec 9)

- **Official FPL:** GW14 is finalized and GW15 is next. The GW15 deadline is
  Dec 12 at 13:30 UTC. These facts are checked independently: automatic
  capture counts a gameweek as complete only when FPL has finished and checked
  it and every assigned fixture has a final scoreline. Provisional results
  do not count. Previously unfinished rounds are tracked separately; a pending
  match never changes the verified upcoming deadline. The current planning
  windows are GW15, GW15–17, GW15–19, GW15–20 and GW15–22, with 10, 30, 50, 60
  and 80 currently assigned fixtures respectively. These are schedule counts,
  not claims about player-model availability.
- The existing unified GW15 V3 edition failed its live roster/schedule check:
  zero schedule changes; two price fields, four availability statuses and
  four chance-of-playing fields changed. The original probabilities are
  preserved, not silently admitted as current. The official validation is
  limited to the measured calendar and roster fields; it does not validate
  every model input. The separately labelled live research path regenerated
  679 website-model player means and 160 team fixture-side forecasts from
  the same official capture, and produced a legal generic £99.9m 4-3-3
  Free Hit draft. That fallback comparison never replaces the selected V3
  edition; a later feed with incompatible source ages was rejected.
- Independently recomputed 5,520 Day 3 team odds and FDR comparisons across
  240 archived fixtures (maximum absolute error 1.35e-14). This verifies the
  selected math downstream of the original projected goal rates; it doesn't
  recreate those rates and the full player feature model from live sources.
- Verified the original starting-XI and captain solver on five real GW15–19
  projection weeks for the same fixed generic squad: 330.5512 projected
  captain-adjusted points; 550 legal XIs checked per week. No transfers or
  chips assumed. The six-week Wildcard adapter accepts verified fixture and
  roster evidence and handles blank/double weeks. The six-week replay cannot
  be labelled historical parity because the matching archived official
  player-eligibility roster is absent.
- The verified unified Master bundle now drives the native 60-second 4K/40-fps
  preview. It passed 2,400 frame timing checks, layout and motion checks. The
  same episode ships a ten-scene pronunciation-normalized script and a local
  synchronization gate. The earlier short Ryan samples remain the only
  verified voice delivery; full-length audio was not sent to external TTS,
  synthesized, posted or mislabelled.
- Phase 1 remains in engineering review, not in migration. Live regeneration
  of the selected Day 3 upstream features/model, independently matched
  multiweek transfer/chip evidence and actual full-length spoken QA remain
  open. None require waiting for GW15 to finish to continue engineering.

This follow-through passed **295 regression tests**: 250 shared-core, 39
original repository and six independent-data tests. It was verified against
the live official calendar, the actual archived V3 edition and exact source
receipts. The changes stay on the isolated MY-FPL-DATA Phase 1 branch.

### Selected-math and multiweek replay follow-through

- Master admission now recalculates the original Day 3 Phase 3 home/away
  goal components and structural ranges, and independently checks the
  downstream Phase 4 odds/FDR. The real GW15 package matches 3,120 Phase 3
  measurements across 240 fixtures exactly (those include the original
  prepared strength/context fields and frozen uncertainty). An otherwise
  identical package with an altered context multiplier or FDR rating fails.
- The paired multiweek scorer checks the same pre-deadline market, separate
  pinned receipts, the same initial squad and full state continuity. Wildcard
  acquisitions persist; Free Hit restores the original squad and cash;
  both preserve saved transfers. Chips are bounded by their original half
  of the season and consecutive Free Hits are refused. A club move may leave
  a carried squad over the club limit until its next transfer. The initial
  squad must be legal; an initial grandfathered state is not inferred.
  The [official FPL chip rules](https://www.premierleague.com/en/news/4679879/whats-happening-with-fpl-chips-in-202627)
  and [official club-transfer exception](https://www.premierleague.com/en/news/4536241/what-happens-when-you-have-four-players-from-one-club-in-your-fpl-squad)
  are the rule references.
- The two-round tests use genuine settled GW13/14 official player results
  to verify the mechanics against independent sums. The comparison squads,
  transfer paths and gameweek prices in that test are counterfactual, not
  historical manager decisions. Authentic Dec 7 forecasts do cover six
  rounds, but the corresponding timed official eligibility/price snapshot
  could not be verified in the read-only source archives. No roster was
  made up from expected minutes; the original six-week Wildcard historical
  replay is not certified on that basis.
- No production workflows or repositories were changed. End-to-end
  regeneration of selected V3 from current upstream sources, historical
  decision validation using a matched roster, and full-length Ryan speech
  verification remain separate open checks. None warrants replacing the
  selected model with the comparison stack or waiting for live results to
  continue engineering.

When the four genuine Phase 2 support tables are present, Master now checks
their content hashes against the pinned original manifest, validates the
fixture-side input chronology, and verifies that Phase 3 consumed the exact
venue-specific club strengths and context multipliers. The Dec 8 archived
edition reproduced 2,880 fixture-context comparisons across all 240 fixtures;
all its team-news rows were explicitly inactive. Nonneutral overrides were
tested separately, not claimed to have happened in the original. Bundles
without any of the supporting frames explicitly report evidence absence;
partly supplied or corrupt frames are rejected. This does not regenerate the
venue strengths, underlying sample weights or news from a live provider.

Final regression for this checkpoint: 263 shared-core tests, 39 repository
tests, and six independent-data tests (**308 passing**). Original model
references, production workflows, other repositories and the Phase 2 lock
are unchanged.

### Shared settings and recovered long horizons

- The saved, read-only presentation contract packages the original Ryan
  settings, five FDR color bands, font families, and 4K heading/caption sizes.
  It does not synthesize narration, render media, run GitHub workflows, or
  migrate any repo. See [the consumer contract](shared_math_contract.md).
- Recovered the Dec 7 original FPL timetable with all 380 source records and
  pinned its canonical hash to the producer manifest. Its 240 upcoming
  fixtures match the authenticated Day 1 V2.2 player forecast. The archived
  analytical export packages 3,395 rows covering 1, 3, 5, 6 and 8 gameweeks:
  636 players have complete projection inputs and 43 are explicitly blocked
  in each horizon. Expected goals sum the original penalty and nonpenalty
  model values; expected assists use the original analytical assist
  component (three points per assist). No unavailable values, percentile
  sums or later roster updates were inferred. These figures are historical
  comparisons, not current V3 or permission for a transfer decision.
- Remaining math validation: the selected Day 3 V3 original forecast still
  needs a verified generation from fresh inputs. Read-only inspection found
  that the original Day 3 runner compiles only under its verification mode
  and runs media under its normal mode; the available model-only runner is
  Day 1, not Day 3. No external run was started. The original six-week
  Wildcard optimizer still lacks a matching timestamped player eligibility
  feed; the recovered timetable is not a player roster. Full-length audio
  is explicitly out of scope, not a reason to hold the math work.

This settings-and-math revision passed 312 regression tests (267 shared-core,
39 original repository, six independent-data). No audio was generated, no
external TTS request was made, and no publishing workflows changed.

### Selected V3 numerical chain

A single nonpublishing replay now runs the selected GW15 math from the
authenticated, previously prepared Day 3 edition, without rewriting timestamps
or executing the production notebook. It reconstructs the original fixture
returns and compares all nine statistics across **3,395 player-fixture rows**,
with zero differences at the pinned tolerance. It also verifies **679
single-fixture gameweek distributions**, their analytical fixture totals,
the prepared team-context/goal-rate math, and the legal generic Free Hit
draft. Multiweek quantiles are not inferred by adding percentiles.

```bash
PYTHONPATH=fpl_vortex_core/src python -m fpl_vortex_core.benchmark.selected_v3_math_replay \
  --source AUTHORIZED_DEC8_ARCHIVE \
  --pins historical_evidence/phase1_validation/master_v3_source_pins.json \
  --roster independent_data/archive/latest.json.gz \
  --roles AUTHORIZED_PINNED_ROLE_ARCHIVE --output LOCAL_SHADOW_OUTPUT
```

The committed receipt covers the full prepared-input numerical chain for
that edition. It does not claim fresh live collection, new feature
generation, historical Wildcard eligibility, model superiority, or
publication approval. Presentation and voice settings are untouched.

The original six-week Wildcard solver also ran successfully as a **generic
prospective research test**: Dec 7 archived V2.2 xPts plus the genuine
December 9 pre-deadline eligibility/price feed. All 679 player identities
and 60 scheduled fixture identities matched; ten prices were newer than the
forecast. The legal squad cost £99.9m. All six lineups and captaincy totals
passed independent checks. The zero solver gap applies to its 218-player
shortlist, not the entire eligible pool. This corroborates the original
optimization math without pretending that the December 9 roster is the
historical December 7 roster, or that the xPts were regenerated December 9.

The selected V3 upstream producer still has no verified safe live math-only
execution path. A new source capture may be admitted only after independently
verifying freshness, model generation and pre-deadline eligibility; the
replayed edition does not receive a new provenance timestamp.

### Independent analytical and optimizer checks

The same chained V3 replay also regenerates the original analytical xPts
from pinned prepared inputs, rather than relying solely on summed published
totals. It checked **3,395 player-fixtures × 16 values = 54,320** analytical
comparisons without mismatch. Original fixture-wide BPS simulations used
4,000 draws, and analytical xPts matched within 2.22e-16 absolute error.
This is in addition to the 1,600-draw returns and 679 weekly distribution
checks above. Prepared inputs still include original team projections,
player features, authenticated role history, fixture rest days, and assist
calibration; they were not regenerated from today’s live data.

For the six-week Wildcard test, a separate enumeration checked all **550**
legal starting XIs in each of the six weeks conditional on the selected
£99.9m squad, including the best available captain. The six raw projected
totals sum to **339.4117 xPts**. Global optimizer optimality is asserted only
within the original 218-player shortlist. This prospective research run
exercises the actual optimizer using authenticated eligibility and prices,
but is distinct from a historical Dec 7 same-time roster replay.

No approved colors, fonts, heading sizes, narration setting, or consumer
workflow changed. Full regression: **320 tests passed** (275 shared-core,
39 repository, six independent-data), plus the reproduced numerical chain
and actual six-week research solve.
