# Canonical forecast incident · 2026-12-31 (US Eastern)

The owner approved a targeted forecast repair before Solver Phase 6. The last verified edition was retained while the producer failed; website refresh run 53067347722 correctly rejected the stale edition. Producer run 53028873563 failed in selected-rate ingestion on the pinned provider checkout 27095e781cb637e1b60fac1f37f9017307032f1e: a GW18 penalty shot had outcome `save` and a blank player ID. The corresponding player-match ledger uniquely recorded one missed penalty. The reconciliation previously accepted `saved` but not `save`.

The repair accepts this observed provider alias as a miss without changing scoring, rates, freshness thresholds, unknown-outcome rejection or identity/count constraints. Regression tests cover alias parity, identity recovery, known-shot counts, ambiguity and unknown outcomes. One pre-existing test expected obsolete missing-ledger wording; it now asserts the existing typed ProviderLedgerPending and its exact fields. Local replay of all GW18 penalty shots reproduced the failure before the fix and recovered both missing IDs from their matching ledgers after it. Selected-rate and provider-recovery tests passed locally (15 tests). Rollback: `rollback/canonical-penalty-save-20261231` at 7ab3ac02d8c8211b5ce601922ec16c44c6ca1b68.

Release gate: verify the consolidated-engine PR checks, then verify a fresh production edition and downstream website ingestion. Do not treat a green workflow alone as evidence of fresh canonical data. Phase 6 remains on hold pending verified recovery. No change to other repos or Solver code is needed for this ingestion fix.

# Schedule and accuracy release · 2026-12-26

Local only on codex/fixture-and-accuracy from afebf87. The owner requested a check-in before any new push while another editor is active. No remote changes or manual workflows have been triggered for this release.

The ESPN schedule refresh loaded 39 matches and 51 team entries across 20 Premier League clubs into the existing minutes model. The daily job retains manual rows and international breaks. Failure before validation leaves the prior file in place. Minutes errors are now grouped by fixture load in the ledger. Two settled weeks are available, so the rotation coefficients stay unchanged.

Validation passed for 75 consumer tests and four congestion tests. After approval, refresh the schedule against current club identities, check upstream changes and open a separate PR targeting main. Check a fresh forecast and its flags after merge. The site compares the archived Vortex forecasts with FPL on the same players.

# Handoff: read first, keep current

## Goal (owner's words, summarised)
This repo is the one maths hub for FPL. It is not an app. Other repos read the data they need from it.
It should refresh every Gameweek, improve from results, and support rank-aware advice.

## Naming rule
To the owner, call it "FPL Data". Never talk about V1, V2 ... V6.

## Status (2026-12-25)
- Live forecast run 51798743639 produced a verified edition, then evaluation and metrics publishing failed because `consumer.verify_forecast` imported sibling module `freshness` as a top-level name. Consumer modules now import siblings as a package from the repository root and as local modules when run from `consumer/`.
- Live forecast staging failed after the morning upgrades because congestion plus xPts reconciliation left `start_probability` one ULP above `appearance_probability`. Published rows are now finalized so `0 <= p(60+) <= p(start) <= p(appear) <= 1` and the 4-bin identities hold.
- Shared readers keep the last verified FPL Data edition by default when it is older than 8/12 hours or the recorded deadline has passed and the next gameweek edition is not published yet. Receipts carry a `STALE_EDITION` diagnostic. Checksum, identity and corrupt files are still rejected.
- A failed new forecast leaves the last published `exports/metrics_current` edition in place. Missing bookmaker odds never fail the forecast. The workflow still maps `ODDS_API_KEY` and `THE_ODDS_API_KEY`; those names were empty in the failed live run, and no other secret name could be confirmed without listing secret values.
- Minutes probabilities are repaired centrally so published rows satisfy `0 <= p(60+) <= p(start) <= p(appear) <= 1` and coherent expected-minutes bounds.
- Every published player-fixture and player-GW row now carries an explicit 4-bin minutes distribution (`0`, `1-59`, `60-89`, `90`) coherent with appearance, start and 60+ probabilities.
- Analytical xPts are reconciled from that 4-bin distribution: appearance 0/1/2/2, partial vs full clean-sheet exposure, and attacking/saves/bonus/DEFCON/cards scaled by bin minutes.
- Fixture congestion uses official Premier League rest days plus a verified external schedule table. An empty table is an offline fallback and never invents European, cup or international fixtures.
- Structured set-piece roles, optional mid-season overrides, and central `price_change_signal` are exported for downstream apps.
- Live odds blend only when a validated snapshot is present. Otherwise status is `not_used` or `NO_ODDS_API_KEY`. Odds are never fabricated.
- The 6-hour live forecast now fetches The Odds API with `ODDS_API_KEY` or `THE_ODDS_API_KEY`, writes `exports/market_odds/validated_snapshot.json` only after strict official-fixture matching, and publishes `scenarios.json` with the metrics edition.
- Accuracy ledger scores per-bin Brier and log-loss when archived forecasts contain the 4-bin fields. GW15-16 archives do not, so those weeks stay unavailable rather than reconstructed.
- Calibration remains off. Only GW15 and GW16 have paired selected live forecasts and settlements.
- Live team rows now apply Dixon-Coles low-score correlation and keep explicit home/away attack-defence splits.
- Bonus points are published as probability-weighted expected bonus (`1*p1 + 2*p2 + 3*p3`) and conserved to the official 6-point match pool. Deterministic 3/2/1 awards of mean BPS ranks are no longer added to xPts.
- Analytical xPts, minutes-bin xPts and distribution means now include the same scoring components, including goals-conceded deductions, saves, cards and expected bonus.
- Goal and assist shares are reallocated from per-90 rates, expected minutes, penalty order and set-piece roles after minutes repair, so team xG sums back to the fixture lambda.
- Team lambdas now discount official attacker absences and raise opponent scoring when defenders or keepers are unavailable, with replacement-level backfill and no named-player rules.
- Yellow-card cliffs, GK save tails, gated empirical-Bayes calibration, correlated scenarios and walk-forward CRPS / team log-loss are part of the hub contract.
- Official FPL news is parsed into per-fixture availability using each kickoff. Injured or suspended players stay at 0 until the parsed return date, then ramp back. Doubtful chances decay toward a healthy baseline over later Gameweeks. Yellow-card cliffs discount the following Gameweek without inventing a ban for an officially available player.
- Same-position teammates are promoted automatically when a regular starter is out or doubtful. Team starter sums stay conserved, set-piece order moves to the next available taker, and `who_benefits` records the replacement.
- Public team-news RSS is collected with a 6-second timeout. Unreachable sources are skipped. A single weak rumour cannot zero an officially available player.

## Cleaned up
- Removed generated `fpl_vortex_core/src/fpl_vortex_core.egg-info/` clutter and ignored `*.egg-info/`.
- `media/master_episode.py` now loads the pinned speech normalizer from the package, not the archived notebook.
- `live-math-forecast.yml` labels the decision resume step as generic decisions.
- Shared contract now pins the new hub modules. Archive identity pins were left in place.

## Left in place on purpose
- `legacy_benchmarks/` and archived notebooks: protected historical originals.
- Approved original analytics scripts and `refresh.yml`: still used by the existing workflow.
- `shared_bundle.py` archive hashes: identity pins, not runtime fallbacks.
- Personalized transfers still need manager state.
- Observed rank-tier EO needs a supplied sample; otherwise the ownership curve is used.
- Live bookmaker blending stays off unless `data/market_odds/validated_snapshot.json` or `exports/market_odds/validated_snapshot.json` is present and valid. A missing key, rate limit or HTTP failure leaves the forecast running without a snapshot.
- External European/cup/international fixtures stay unused until `configs/external_schedule.json` is filled with verified matches.

## Forecast review (2026-12-25)
- GW15-16: points error beat simple averages. Too few weeks to change the maths.
- `reports/calibration_availability.json` records the inventory and a GW15-fit / GW16-holdout diagnostic. No correction is applied.
- Website research forecasts for GW10-14 are a different model family and are excluded from live-hub calibration.
- Official GW1-14 settlements exist, but there is no matching selected live pre-deadline forecast archive.

## Market odds
- Live forecast blends bookmaker odds only from a validated snapshot. Status is `blended`, `not_used`, or `NO_ODDS_API_KEY`.
- Each 6-hour live run fetches soccer_epl h2h and totals, matches events to official FPL fixtures, and writes implied lambdas only for strictly matched games.
- Catalog branch has GW16 closing comparison 10/10 and GW17 pre-deadline coverage 10/10, last observed 2026-12-24 15:36 UTC from Football-Data.co.uk.
- Those files are comparison products. They are not live xPts inputs.
- Original analytics odds capture is optional and needs `ODDS_API_KEY`. Missing key is reported, not silently replaced.

## Auto-update loop
- Live forecast last succeeded 2026-12-25 06:09 UTC. The 12:17 UTC schedule had not appeared by 13:16 UTC.
- After each live forecast, settled weeks are archived and scored. The evaluation job now also refreshes the accuracy ledger and calibration report.
- Calibration stays diagnostic until 6+ scored Gameweeks. The report now counts scoreable archived pairs and identifies the earliest and latest scored weeks automatically; confirmations still require official finished and data_checked flags and final fixture outcomes. The draft reader repair and calibration regression passed 19 focused tests locally; complete CI and live forecast verification remain pending.
- Current-only consumer reader: tested strict official deadline/gameweek and freshness checks, including a target change during download. 28 focused tests pass. Existing consumers retain compatibility mode until individually verified; no cutover or fallback to archived math authorized.
- Graphics refresh is failing because Google OAuth secrets are missing. That is a credential gap, not a silent odds fallback.

## Next step
Review and merge the automatic availability, role-redistribution and team-news pipeline. After merge, re-run the live forecast on `main` so the published edition restores players after parsed return dates and promotes same-position replacements. Keep calibration diagnostic until 6+ scored Gameweeks. Ask the owner for team ID, selling prices, bank and chips before running a personalized transfer plan. Restore Google OAuth secrets if graphics publishing should resume. Fill `configs/external_schedule.json` only with verified European, cup and international fixtures.

## Auto log
<!-- AUTO -->
Updated: 2026-12-26 19:58 UTC on `codex/fixture-and-accuracy`

Files in this commit:
- fpl_vortex_core/tests/fixtures/published_gw17.json.gz
- fpl_vortex_core/tests/fixtures/published_gw17.json.source.json
- fpl_vortex_core/tests/test_minutes_coherence.py
- fpl_vortex_core/tests/test_points_reconcile.py
- fpl_vortex_core/tests/test_projection_math_fixes.py

Previous commits:
- 2741a96 Refresh confirmed cup fixtures and track minutes error by fixture load
- afebf87 Archive selected FPL forecast and settled evaluation [skip ci]
- 10fb877 Publish provisional FPL metrics [skip ci]
- 30460fe Update accuracy ledger [skip ci]
- 7a9e8cf Archive selected FPL forecast and settled evaluation [skip ci]
<!-- /AUTO -->
