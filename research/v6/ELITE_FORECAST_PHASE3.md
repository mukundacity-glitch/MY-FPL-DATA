# Absolute Forecasting Accuracy mandate — Phase 3 research checkpoint

**Status: NO PRODUCTION PROMOTION.** MY-FPL-DATA only; isolated branch
research/phase3-joint-minutes. Do not merge the divergent research branch onto
main; cherry-pick independently validated components only after the prospective
gate. The original selected forecasting path and archived V1–V5 files remain unchanged.
The intended standard is demonstrably better forecasts, not complexity, not matching
commercial systems. No claim of superiority without a paired external archive.

## 3A — independent reproduction and root cause

Reproduced exactly 144/467 independent starts > appearance and 50/467
infeasible xMins/event combinations using the SHA-pinned December 18 archive,
original GW16 provisional V6 forecast, and settlement. The 144 comprise status
available 67, injured 52, doubtful 16, unavailable 7, not available 1 and suspended
1 (literal FPL status codes a/i/d/u/n/s). All 50 minute-bound violations:
status a, upper-bound exceeded. For example xMins=90 and P(minutes>0)=P(60+)=.995
implies a maximum mean 89.55, so cannot be a probability distribution.

V6 research path: vortex_math/metrics.py calculate() calls
_core/player.py xmins_estimate() then fixture_projection() and
_appearance_components(). xmins_estimate() weights the last six minutes,
floors repeated starters at 78/72, multiplies reported chance and again status
factor (possible duplicated availability evidence, not proven causal without
earlier paired news snapshots). _appearance_components() caps P(play) at .995,
P60 = P(play)*clamp((xMins-25)/50). Independent candidate_start_probability()
uses observed start history and cohort prior, never the current availability
fields. Different conditioning explains inconsistencies, including 67 currently
available. No cap/floor bandaid and no change to production mathematics.
All these probability definitions are positive playing minutes; card-only
appearance needs separately attributed discipline for official autosubs.

The *actual selected production* source is distinct. Main pinned
b5d1c7f2ac6e08d7a887b93b8db164ee4880feaa uses live-math-forecast.yml →
fpl_vortex_core.publishing.current_predictions → master.calculate_predictions →
day3_player_forecast.forecast_from_history → selected original notebook-backed
fixture forecast. The publishing adapter sums fixture xMins and analytical
xPts; it also derives start-any across multiple fixtures by an independence
product. independent_data/vortex_forecast.py reads the verified edition rather
than recalculating. The archived selected weekly forecast includes xMins/xPts
but omits start/appearance/60 probabilities; do not assume the V6 defect count
is the production defect count. The original notebook is external to the
portable archive; a line-by-line independent production minutes probability
replay across all dates remains unavailable. The existing selected predeadline
GW15 and GW16 archives have verified payload checksums and fixture schedules.
No archived V1–V5 modification and no release policy change.

## 3B/F — chronological test and results

Run with optional isolated dependencies (requirements-elite.txt). Pinned raw
archive digests in elite_minutes_report.json; all inputs come from specific
Git commits. Selection uses only OOF GW10–12, review GW13–16 (1,859
previously appeared player-week pairs). Fit each origin only from earlier
rounds whose fixtures were settled before a conservative kickoff +6h boundary.
The historical archive is a later snapshot, so retrospective corrections and
unverified earlier roster membership limit claims. Previous research has
already examined these review outcomes; they are not an untouched holdout.
Original GW16 V6/selected-production forecasts really were issued before
deadline; the new candidate replay is retrospective, not prospective.
No post-deadline injury/price/team context in model fitting. Fixed
non-inferiority margins: minutes MAE +0.5, RMSE +0.5, probability Brier +.005,
log loss +.01; these are explicit research tolerances, not proof of rank value.

| Challenger | xMins MAE | xMins RMSE | Start Brier | Appearance Brier | 60+ Brier |
|---|---:|---:|---:|---:|---:|
| V6 reference (archived/neutral historical) | 18.576 | 28.966 | .1390 | .1636 | .1765 |
| Existing tilted PMF | 18.576 | 28.966 | .1489 | .1360 | .1547 |
| Empirical recent | 21.079 | 27.531 | .1390 | .1333 | .1403 |
| Hierarchical empirical Bayes Dirichlet (not full dynamic Bayes) | 25.868 | 29.177 | .1500 | .1417 | .1505 |
| Conditional logistic | 20.031 | 27.168 | .1266 | .1285 | .1332 |
| Regularized histogram gradient boosting | 19.705 | 27.121 | .1270 | .1285 | .1347 |
| Discrete conditional duration hazard | 20.527 | 27.202 | .1266 | .1285 | .1336 |
| Reliability-weighted mixture | 20.691 | 27.022 | .1276 | .1273 | .1337 |
| Constrained OOF stack | 19.880 | 27.000 | .1256 | .1271 | .1326 |
| Logistic with recency removed | 24.352 | 30.094 | .1576 | .1566 | .1592 |

All distributions coherent. Ensemble selection optimizes mean event Brier plus
mean squared minute error scaled by 90², not actual downstream decisions. OOF
stack weights logistic .4601, boosting .2069, hazard .2524, prior tilt .0806,
other ~0. All weights nonnegative sum 1. Soft mixture uses inverse earlier
OOF proper loss, deliberately not a calibrated error covariance claim.
Stack start/appearance/60 Brier reductions approx 9.6%/22.3%/24.9%; xMins
MAE **worsens** 1.30. Four-block paired bootstrap illustrative:
stack minus reference MAE +.597 to +2.178, start Brier −.01894 to −.00786,
appearance −.04622 to −.02359, 60+ −.05492 to −.03296. Too few blocks for
strong inference. All log losses, calibration bins, CRPS, haul Brier,
Spearman and per-fold counts are in the machine report. Recency ablation
worsens scores: retain for research. More complex boosting/hazard did not
clearly dominate logistic; full multilevel availability model, competing
manager/role effects, CatBoost/LightGBM, and multi-season experiments remain
unverified. Sklearn histogram gradient boosting is the current free baseline,
not a claim of external model implementation.

**Actual production comparison, paired IDs in original selected archives:**
GW15 n=466: incumbent minutes MAE18.486 vs stack19.903; xPts MAE1.657 vs
empirical-points stack1.718. GW16 n=467: incumbent minutes MAE17.284 vs
stack18.852; xPts MAE1.551 vs stack1.582. V6 archived minutes MAE16.182,
xPts MAE1.525. The production archive omits the event probabilities so
a matched probability benchmark against production is not yet possible.
No candidate exceeds both incumbent point metrics and the minute gate.
Do not interpret a reduction in Brier as a promise of better transfers.

## 3C — correlated lineups, cold start, convergence

elite_lineup.py conditions Bernoulli starts on exactly one GK and ten
outfield starters per team using forward/backward Poisson-binomial DP.
Marginals are exact, sampling obeys lineup constraints, and conditional
minute distribution by start status is preserved. It does not yet model
tactical outfield formations or substitutions as a correlated team process.
One exploratory GW16 full-roster replay: 683 players, including 216 with no
prior played minute in the archive. All 216 had historical observation rows,
but actual historical membership not authenticated; 2 appeared, 0 started.
They are extrapolation, with separate scores. Predeadline status a=92,
u=99, i=23, d=2. Independent vs conditioned all-player xMins MAE 14.971→14.127,
start Brier .0753→.0745; warm 467 MAE 19.043→18.469; cold 216 MAE 6.168→4.742.
Exact expected starters 11 per team; simulated 20,000 per team exactly legal.
Maximum marginal deviation over all teams at 1k/5k/20k draws .0353/.0191/.0102.
Analytic marginals do not need simulation. No global identity guarantee for
new transfers, injury returns, manager changes, or DGW/blank slates;
unsupported rounds are withheld in the prospective prototype.

## 3D/E/G — accuracy beyond minutes

Current points challenger reweights an empirical distribution of observed
official total points conditional on jointly modeled minute/start class.
It includes nonlinear scoring indirectly via actual totals, not a new
fixture-conditioned event model. No double counting of legacy points.
xPts, full points PMF and haul calibration reported. It is inferior to
production in the matched xPts comparisons above. Do not promote.
Further work requires timestamped market, roles, manager/availability,
fixtures and player event evidence across seasons before feature ablations;
lineup/bench/transfer/chip/rank replay requires independently verified
predeadline squad purchase prices, budgets, chip and FT state. The archive
does not establish these for a repeated historical manager-panel. Existing
transfer replay scorer in main can be reused read-only. No fabricated
multi-week regret, historical manager states or competitor projections.

Independent methodological references (checked December 24, 2026):
- https://docs.fplreview.com/the-model/projections/xmins/ — simulated,
  calibrated minutes and nonlinear expected point effects.
- https://docs.fplreview.com/the-model/projections/massive-data-model/ —
  weighted scoring events, market and news inputs.
- https://solioanalytics.com/qa/ — rolling team strength, scenario planning.
These public descriptions are principles only; no proprietary methods,
data or projections imported. Fair comparative superiority remains unverified.

## 3H — prospective process

elite_shadow.py freezes a fresh (≤8h) archive before the deadline and
records source commit, archive digest, provider, code hashes, training sample,
minutes and point distributions, identity and coverage. Unique file
creation rejects overwrites. It can settle only after a matching official
complete single-fixture round. Capture the early GW17 research receipt now,
then compare deadline-near captures and actual selected production editions
with timestamps recorded. The conditional logistic model and constrained
XI variant are shadow-only; neither passed the retrospective acceptance gate.
Run at least 4–6 prospective gameweeks, extend on inconclusive results;
the promotion gate requires predictive non-inferiority, coverage,
zero violations and validated decisions. No automatic promotion.
Track separate warm/cold cases and withhold unsupported formats.

Reproduction:
```sh
# Three pinned gz inputs named in JOINT_MINUTES.md; production selected archives
# from main b5d1c7f at forecast_archive/selected/2026-27/gw15.json.gz and gw16.json.gz.
python -m pip install -r research/v6/requirements-elite.txt
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=. python research/v6/elite_minutes_validation.py pre.gz forecast.gz actual.gz gw15.gz gw16.gz
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=. python research/v6/elite_lineup_validation.py pre.gz actual.gz
PYTHONPATH=. python -m unittest discover -s research/v6 -p 'test_*.py'
# Reconstitute frozen early receipt (four ordered compressed parts)
cat research/v6/shadow_receipts/2026-27/gw17-early.json.gz.part-* | gzip -dc > /tmp/gw17-early.json
PYTHONPATH=. python research/v6/elite_shadow.py settle /tmp/gw17-early.json settled_archive.gz /tmp/gw17-result.json
```
Early receipt issued 2026-12-24T19:31:15.125022Z before GW17 deadline
2026-12-26T11:00:00Z, 686/686 players (both candidate models), payload
SHA256 2b25f434c5c91ba92ff3ae9fc80e6ce78831c43b273090a274f3394159de77ce.
This is genuinely prospective capture, not yet a result.

## Follow-up — soft mean reliability and decision probe (Dec 24)

A second study explicitly tested a KL minimum-distortion tilt of the
conditional logistic distribution toward a *blend* of independently estimated
minutes and legacy xMins. No player-specific fix. Strength grid 0/.2/.4/.6/.8/1
with selection using only GW10–12 OOF metrics and prespecified non-inferiority
constraints. Selection chose strength 0.0 (unmodified logistic). In retrospective
GW13–16 review, unselected strength .6 had MAE 18.921, RMSE 27.432, start/
appearance/60+ Brier .1309/.1283/.1385; this combination appears promising but
**must not be cherry-picked** from reviewed outcomes. The selected candidate
still fails the review MAE criterion. Full results in elite_reconcile_report.json.
One more prospective candidate may be registered with a frozen strength,
but cannot retrospectively substitute the winner. Current prospective receipt
and protocol remain fixed.

The controlled decision probe evaluates 100 distinct valid £100m squads drawn
using predeadline GW16 prices and roster IDs, fixed RNG, positional quotas
and maximum three per club; no invented manager purchase or transfer state.
All use exact best projected XI plus captain, captain/vice and ordered bench,
settled automatic substitutions including card-only appearance where attributed.
Each squad sees the same real GW16 outcomes, so these are correlated
controlled examples, not 100 independent manager decisions. Hindsight XI
regret is an illustrative comparator, not a calibrated global optimum.
The points prototype's lower average captain regret does not offset its
slightly worse actual points.

| Forecast | Mean points | Hindsight-XI regret | Captain regret | W/T/L vs production |
|---|---:|---:|---:|---:|
| Actual selected production | 30.95 | 4.79 | 4.22 | 0/100/0 |
| V6 provisional | 29.89 | 5.85 | 4.83 | 20/43/37 |
| Conditional logistic + empirical points | 30.81 | 4.93 | 4.04 | 24/43/33 |

No decision superiority, no transfer/chip/rank result. Future study must use
verified multi-GW states and appropriate opportunity cost rather than simulate
historical buy prices or FT balances. Reproduce:
```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=. python research/v6/elite_reconcile_validation.py pre.gz forecast.gz actual.gz
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=. python research/v6/elite_decision_probe.py pre.gz forecast.gz actual.gz gw16.gz
```

Regression results: 64 tests passed in the isolated research environment,
including 12 research tests for PMF, conditional lineup, and reconciliation.
Existing CI installs the package only; optional research dependencies are not
installed there, hence optional tests skip rather than add dependencies to
production. The previous research CI run 51653766491 succeeded with
52 existing tests passing and 8 optional skips. No production schedule,
dependency, release policy or existing code was changed.
