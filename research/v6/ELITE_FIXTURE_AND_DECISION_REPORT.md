# Phase 3E–G follow-up — fixture event model and policy accuracy

Research-only. Production main and archived V1–V5 remain byte-for-byte
untouched. Do not merge into production or replace the existing consumer
contract. The absolute accuracy mandate requires prospective validation
before promotion; a better point estimate alone isn't enough.

## Evidence and input lineage

GW15: authenticated predeadline archive at main
b5d1c7f2ac6e08d7a887b93b8db164ee4880feaa
path fpl_vortex_core/tests/fixtures/independent_archive_4a18831.json.gz
SHA256 4a18831a1d109ef92b549223c6ef0f06776fa1d0d45b56460041104096d4b707,
captured Dec 8, GW1–14 settled. GW16: pinned Dec 18 archive
7d3a8082a5c36184d95fef8acd18a7da857ffd0e819565fa1fd615408f34a129.
GW16 settlement SHA256 174ba6017de5b4ced9302c0cbc97baaf8b9538d7199bd2767ef3ee33a971c2bc.
Selected production forecast archives exact compressed hashes from
elite_minutes_validation.PROD_SHA, embedded payload checksums, same
official fixture IDs and player roster. Production timestamps are later than
historical raw input captures: report the difference, not a claim of equal
information. All research code written after settlement. Neither GW15 nor
GW16 is an untouched final test. The selected production team goal rates
are used as an input to this first fixture challenger; independent team
strength model is benchmarked separately, not substituted.

## Fixture simulation

- Full authenticated predeadline roster, conditional logistic minutes law from
  settled prior rounds; exact conditioned starting XI (one GK, ten outfield).
  Pair departures with replacements, <=5 changes per club, <=990 team minutes;
  early dismissal leaves vacancy. Excess predicted departures censor to full
  time. The resulting marginal changes are measured, not claimed unchanged.
- Common team Poisson goals and simulated event times, each allocated to
  one active scorer or an opponent own goal. At most one FPL assist from an
  eligible, distinct player per goal. Goals conceded are shared among
  active defenders/keepers and dismissed players' continuing liability.
- Goal/assist shares from earlier individual xG/xA, partial pooling by
  position using median positive player exposure estimated from history.
  Saves, defensive contributions and rare penalties modeled at event count
  level, with exposure; penalty save counts once in saves plus its own
  official award. Prior observed own-goal, assist and penalty-miss/save
  rates provide probabilities. Official rules applied once. No multiplication
  of xPts by another xMins factor.
- BPS ridge conditional on position, duration, goals, assists, clean sheets,
  conceded goals, saves, cards and defensive contributions. Residual sampled
  by position/duration; shared match ranking allocates bonus with ties.
  80/82 playing observations omitted from BPS fit due to missing BPS fixture
  attribution, not treated as zero. Other attributed events retained.
- Official score kernel validated against all **9,267 (GW15 prior)** and
  **9,950 (GW16 prior)** player-fixture records, zero disagreements.
  Vectorized kernel has randomized parity tests.
- Two variants: no current availability adjustment vs exactly one official
  reported chance multiplier. Chance unknown remains unchanged. No duplicate
  status multiplier, no player-specific heuristic. This is a candidate using
  an official reported probability, not a proven calibrated probability.
- Rare goalkeeper deputising, substitute-on/substitute-off sequences,
  tactical formations, post-pitch discipline and red-card event timing are
  simplified. Poisson count distributions and BPS residuals may be
  overconfident; match dependence is substantially richer but not a fully
  calibrated game simulation. Market odds and prior seasons not authenticated
  for a fair independent comparison. Blanks/doubles withheld in this model.

## Paired scoring results (2,048 scenarios per fixture, no promotion)

| Cohort | Selected production xPts MAE | Fixture model with chance MAE | Production RMSE | Candidate RMSE |
|---|---:|---:|---:|---:|
| GW15 warm (466) | 1.65680 | 1.63493 | 2.57756 | 2.64640 |
| GW16 warm (467) | 1.55064 | 1.46991 | 2.49267 | 2.45730 |
| GW15 all (679) | 1.139 | 1.173 | see report | see report |
| GW16 all (683) | 1.062 | 1.057 | see report | see report |

Full-roster paired fixture-block bootstrap (20 fixtures, only two independent
temporal blocks): candidate minus production xPts MAE +0.01483, illustrative
95% interval [-0.01780,+0.04718]; xMins MAE +0.49580, interval
[-0.39670,+1.43739]. **Non-inferiority not demonstrated**. Warm-cohort improvement
alone would cherry-pick: cold players overpredicted. All 1,362 rows zero
mathematical coherence violations. Stratification includes positions, price
bands, reported availability and prior selection risk. Haul Brier, calibration,
xPts CRPS, rank correlation and actual minutes error in machine report.
2,048 sample size chosen as the first tested size satisfying mean change
<=0.04, max change <=0.25 xPts versus its nested 1,024 sample prefix in
both variants/rounds (actual means .027–.034, maxima .181–.233).
This convergence check concerns xPts means, not reliable extreme tails.
No proof of superiority against external platforms.

Cold-start diagnostic: GW15 predeadline roster 213 cold, one appearance;
GW16 216 cold, two appearances. Fit a prior-roster Jeffreys pooled appearance
posterior from GW15 only (.007009). GW16 cold candidate probability from
fixture model averaged .1091, Brier .04769, log loss .15845; simple posterior
Brier .00918, log loss .05290. This identifies a concrete improvement to
research, not grounds to replace the already-frozen GW17 forecast or promote
a model selected after observing GW16.

## Independent team goal challenger

Regularized attack/defence Poisson GLM; chronological GW4–9 hyperparameter
selection, selected ridge 10/no decay. GW10–16 review 70 real fixtures:
league pooled MAE .96365, fitted .90329; scoreline log loss 3.07691→3.00220;
WDL multiclass Brier .64844→.61148; clean-sheet Brier .17878→.18002 (worse).
Nonnegative shared bivariate rate estimated solely from earlier OOF residuals,
same means, scoreline loss 3.00477 (not an improvement). Actual production
lambdas on GW15: challenger MAE 1.11584 vs 1.14787; GW16: .87308 vs .76596.
Do not substitute. Earlier fixtures from later settled snapshot; possible
retrospective corrections. No prior-season promotion. More complex
market-informed models require lawfully archived information.

## Controlled policy replay (not actual managers)

One constructed squad based on earlier observed form, actual predeadline
market prices and £100m limit. Explicit synthetic initial purchase prices
equal prices known at GW15, FT=2 and all first-half chips hypothetically
available; not a claim about the user's team. Exact position quotas and
club cap, tenths budget, half-rise sell-price, atomic transfers, free-transfer
bank max 5 and chip-specific costs. Free Hit restores permanent squad and
bank; Wildcard retains banked FTs. Plan through GW19 with archived forecasts
and fixed known prices as an explicit future-price scenario; reoptimize in
GW16 from actual next predeadline prices. Bounded beam plus MILP-generated
Wildcard/Free Hit candidates; exact restricted-action oracle test. Roll
comparison is a constrained first-week roll with future options, not only
an always-roll baseline. Terminal future flexibility beyond horizon is
unpriced. The candidate replaces only current-GW forecast in replay; future
weeks use the selected production projections, not fabricated challenger
points. Actual settled lineup, bench order, captain and chip points net of
hits for the two actual weeks only.

| Policy | GW15 actual | GW16 actual | Two-GW actual net |
|---|---:|---:|---:|
| Selected production projections | 64 | 78 | 142 |
| Joint fixture chance current-round forecast | 67 | 96 | 163 |
| Always roll without chips | 48 | 83 | 131 |

One synthetic squad × two GWs, shared actual outcomes. Not a robust historical
decision or rank superiority result. For each plan, report constrained-roll
EV differential, first-week paired Monte Carlo win/tie/loss and interval,
legal action/pruning counts, MILP status; these are uncalibrated first-GW
probabilities and deterministic future EV, **not full stochastic multiweek
policy or green-arrow probabilities**. No top-10k cohort evidence. Chips only
first-half GW15–19; no unsupported mid-half reset extrapolation.
Rule sources: https://www.premierleague.com/en/news/2174907 and
https://www.premierleague.com/en/news/2174900/fpl-basics-explained-how-to-use-your-chips
and https://fantasy.premierleague.com/help/faqs (checked Dec 24, 2026).

## Prospective receipt, promotion gate and licensing

First fixture-points shadow issued Dec 24 2026 20:14:52.318995 UTC, before
the GW17 Dec 26 deadline. 686/686 roster players, 2,048 shared fixture
scenario draws. Immutable receipt payload SHA256
8af95e5a66cdff883e35026186504670d614c670a62026426a280c5bc92ad8bb;
scenario NPZ SHA256
4eca1f515c899f7558e46e43303f308aa6e87c77ae867bfcc81545a504111b0f.
Source and production forecast captured before deadline, actual results not
yet known. Preserve exact code hashes. Capture deadline-near archive separately.
Use elite_fixture_shadow.py and elite_promotion_gate.py for six qualifying
settled prospective blocks. Bootstrap by GW, require coverage, zero coherence
violations and predeclared non-inferiority (xPts MAE/RMSE +.05, xMins +.5).
Production event probabilities/haul baseline and authenticated downstream
decision cohort are missing, so the gate is fail-closed. No automatic activation.
For raw selector comparisons, retain original selected model rather than
promote this candidate.

External superiority remains unverified. Solio public agent endpoint exists
but the current Terms of Service expressly restrict automated extraction
and AI/model testing; do not collect their data for a model benchmark
without a separate written permission. See
https://solioanalytics.com/legal/terms-of-service/ (checked Dec 24).
FPL Review premium exports exist, but no lawful historical timestamped
paired archive/access established; do not buy or bypass. Methodological pages:
https://docs.fplreview.com/the-model/projections/xmins/ and
https://docs.fplreview.com/the-model/planner-interface/export_projections/.
No third-party forecast raw data imported.

## Reproduction

Use optional research dependencies from requirements-elite.txt only.
All raw inputs are public official data retained in authenticated MY-FPL-DATA
archives, not new proprietary data. Commands:
```sh
PYTHONPATH=. OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python research/v6/elite_fixture_validation.py pre15.gz prod15.gz pre16.gz prod16.gz settled.gz 2048
PYTHONPATH=. OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python research/v6/elite_fixture_diagnostics.py pre15.gz prod15.gz pre16.gz prod16.gz settled.gz
PYTHONPATH=. OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python research/v6/elite_policy_validation.py pre15.gz prod15.gz pre16.gz prod16.gz settled.gz
PYTHONPATH=. python research/v6/elite_team_challenger.py settled.gz prod15.gz prod16.gz
PYTHONPATH=. python research/v6/elite_cold_start.py pre15.gz pre16.gz settled.gz
PYTHONPATH=. python -m unittest discover -s research/v6 -p 'test_*.py'
cat research/v6/shadow_receipts/2026-27/gw17-fixture-early.npz.part-* > /tmp/gw17-fixture-early.npz
PYTHONPATH=. python research/v6/elite_fixture_shadow.py settle research/v6/shadow_receipts/2026-27/gw17-fixture-early.json /tmp/gw17-fixture-early.npz settled_future.gz /tmp/gw17-fixture-result.json
PYTHONPATH=. python research/v6/elite_promotion_gate.py [receipt.json settlement.json ...]
```
75 local regression tests passed with research dependencies; existing GitHub
workflow unchanged and optional modules skip if not installed.

## Follow-up: authenticated cold-start full-fixture challenger

The earlier cold posterior from GW15 was inserted into the positive-minute
mass of cold players only and tested through the full match simulation in
GW16. Official zero-chance inputs remained zero. This is a new candidate
after reviewing GW16, so the single GW16 replay is a development check,
not untouched final validation. Full 683-player results:

| Metric | Selected production | Previous fixture chance | Cold posterior fixture |
|---|---:|---:|---:|
| xPts MAE | 1.06171 | 1.05740 | 1.03007 |
| xMins MAE | 11.91581 | 12.46032 | 11.75609 |
| xPts RMSE | 2.06152 | see machine report | 2.03454 |
| xMins RMSE | 21.26450 | see machine report | 20.08090 |
| Cold cohort xPts MAE | .00463 | .16553 | .02556 |
| Cold cohort xMins MAE | .31019 | 3.43774 | .70178 |

Cold residual errors remain worse than production for this one round.
Warm cohort xPts MAE 1.49468 vs production 1.55064 and minutes MAE
16.86901 vs production 17.28372. The new model improves all-roster mean
errors in this development fold but still requires independent evidence.

A **separate** prospective cold model was frozen using the two verified
earlier cohorts (429 cold player-weeks, 3 appearances, Jeffreys posterior
0.00813953) available before GW17. No subsequent outcomes
or prior shadow receipts changed. 686/686 players with 2,048 shared
fixture draws, captured 2026-12-24T20:20:29.642161+00:00 before deadline.
Payload SHA256 9c7d7a52bba657e75dce1de8bb696d908103655f8cd6a001754e89215d2ee561.
Scenario SHA256 2670ef9dd9ffea937439dd50716eec022e3c04c5431dd179a3384053dec23d88.
Exact model code hashes verified. Keep this series separate; the
posterior stays frozen for the six-GW prospective comparison. Capture new
deadline-near receipts with the same version, and compare full cohort
plus warm/cold separately; do not select among models on reviewed GW17.
Reproduce retrospective phase with:
```sh
PYTHONPATH=. OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python research/v6/elite_cold_fixture_validation.py pre15.gz pre16.gz prod16.gz settled16.gz 2048
# Prospective separate model (only while valid predeadline, source <=8h):
PYTHONPATH=. OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python research/v6/elite_cold_fixture_shadow.py current.gz selected.gz main_commit /tmp/cold_receipt pre15.gz pre16.gz settled16.gz --n 2048
```
