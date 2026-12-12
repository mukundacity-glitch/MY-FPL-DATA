# Independent decision hub extension (research staging)

This additive branch preserves the existing canonical forecast edition, metric
views, official scoring, archived WC/FH optimizers, and six-hour refresh.
Nothing in the existing production path is changed.

## New private decision interface

`fpl_vortex_core.decision_engine.planner.plan_routes` accepts caller-verified
manager state, a canonical player market and a complete week-by-player expected
points matrix. All monetary inputs are integer tenths of GBP millions. It
evaluates no-transfer rolls, up to two ordinary net transfers per week,
Bench Boost, Triple Captain, and separately supplied legal WC/FH squad candidates.
It respects purchase/selling prices, bank, legal positions, clubs, FPL hit
costs, free-transfer rollover, chip half-season limits, and Free Hit reversion.
The objective is expected points after hits over up to ten rounds; the search
uses a bounded beam and is not globally optimal. It holds observed prices fixed.
It does not model auto-sub/vice expected points or independently acquire a
personal WC/FH squad. Actual manager-state authentication, integration into the
verified current-edition reader, candidate generation and live benchmark
evidence remain required. Never put private manager inputs in shared exports.

## Rank

`rank_scenarios.conditional_top_rank` measures the strict success fraction of
supplied joint own-score/field-cutoff draws, separately reporting ties. It is
not a field simulator and returns a null calibrated probability. A real rank
model needs pre-deadline rank cohorts, player/fixture correlated outcomes,
field ownership/captaincy and chip/transfer distributions, then walk-forward
calibration with held-out samples. Do not present the conditional fraction as
a real-world chance. No new data providers or credentials are added.

## Parity and evaluation

Use the existing current forecast receipt and metric manifest for all public
consumers. Require the same forecast SHA, season, target deadline, model
versions, fixture/player identities and budgets/horizons before comparing.
WC-FH and FPL FDR remain independent until migrated separately. Preserve the
existing selected-forecast archive and promotion gates; historical replay is
not prospective superiority. Add private manager replay and field calibration
evidence before release; no automatic promotion.

Run `python -m unittest discover -s fpl_vortex_core/tests -p test_private_planning.py -v`
after installing the package, followed by the full existing suite. No
downstream changes, workflow activation or automatic publishing are authorized
by this staging interface.

The local `consumer/plan_manager.py` CLI validates the existing forecast receipt
and accepts an externally verified manager state file. It writes a new private
0600 output file; it does not authenticate or collect live manager state.
Current-edition generic WC/FH squads are considered as candidates, not as
personal-optimal drafts. The `consumer/compare_consumer_math.py` CLI compares
declared normalized consumer rows and fields against the canonical edition,
rejecting mismatched hashes, identity, duplicated rows and numeric differences.
Full parity cannot be declared without actual downstream exports.
