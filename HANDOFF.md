# Handoff: read first, keep current

## Goal (owner's words, summarised)
This repo is the one maths hub for FPL. It is not an app. Other repos read the data they need from it.
It should refresh every Gameweek, improve from results, and support rank-aware advice.

## Naming rule
To the owner, call it "FPL Data". Never talk about V1, V2 ... V6.

## Status (2026-12-25)
- Minutes probabilities are repaired centrally so published rows satisfy `0 <= p(60+) <= p(start) <= p(appear) <= 1` and coherent expected-minutes bounds. Non-finite rows are blocked from decision-ready output.
- Published player-fixture and player-gameweek rows now carry model-implied outcome distributions: std/variance, p10/p25/p50/p75/p90, `p_10plus`, `p_15plus`.
- Hub modules exist for personalized multi-GW transfer/hit planning, two-half chip timing, and live projected EO with rank-aware captaincy.
- Freshness policy retains the last verified edition until the deadline with a `STALE_EDITION` diagnostic instead of a hard blank-out.
- Accuracy ledger still scores GW15-16 only. Calibration stays off until 6+ scored Gameweeks.

## Gaps found
1. Personalized transfer plans still need the owner's squad, selling prices, bank, free transfers and chips. The planner is ready; it is not auto-run without that state.
2. Observed field EO still needs a verified cohort sample. Live EO is a projection from overall ownership, not a field sample.
3. Outcome distributions are model-implied and uncalibrated. Do not fit position/minutes corrections on two scored weeks.
4. Approved historical identity pins remain in the shared contract. They are not runtime fallbacks.

## Forecast review (2026-12-25)
- GW15-16: points error beat simple averages. MID under-predicted and DEF over-predicted both weeks; 60-75 minute group over-predicted. Too few weeks to change the maths.
- `consumer/accuracy_ledger.py` records this each day. `consumer/calibration.py` refuses to apply corrections before 6+ scored Gameweeks and a hold-out week.
- Root cause of GW17 `p(60+) > p(start)`: start and 60+ rates are fitted separately, so a 60+ substitute appearance can invert the order. Short-rest multipliers were also applied independently. Expected minutes could sit outside the appearance/60+ support (Angulo, Tutierov, Mfuni).

## Next step
Ask the owner for FPL team ID, selling prices, bank and chips, then run the personalized transfer planner on the current edition. After 6+ scored Gameweeks, trial calibration on a hold-out week.

## Auto log
<!-- AUTO -->
Updated: 2026-12-25 13:12 UTC on `cursor/fpl-data-hub-upgrade-35e1`

Files in this commit:
- .githooks/pre-commit
- .github/workflows/accuracy-ledger.yml
- .github/workflows/live-math-forecast.yml
- AGENTS.md
- CLAUDE.md
- GEMINI.md
- README.md
- consumer/README.md
- consumer/accuracy_ledger.py
- consumer/calibration.py
- consumer/consumer.json
- consumer/current.py
- consumer/freshness.py
- consumer/metric_exports.py
- consumer/test_accuracy_ledger.py
- consumer/test_current.py
- consumer/test_freshness_and_calibration.py
- consumer/test_metric_exports.py
- consumer/test_verify_forecast.py
- consumer/verify_forecast.py
- fpl_vortex_core/pyproject.toml
- fpl_vortex_core/src/fpl_vortex_core/contracts/shared_bundle.py
- fpl_vortex_core/src/fpl_vortex_core/decision_engine/chip_planner.py
- fpl_vortex_core/src/fpl_vortex_core/decision_engine/lineup.py
- fpl_vortex_core/src/fpl_vortex_core/decision_engine/live_ownership.py
- fpl_vortex_core/src/fpl_vortex_core/decision_engine/transfer_planner.py
- fpl_vortex_core/src/fpl_vortex_core/media/master_episode.py
- fpl_vortex_core/src/fpl_vortex_core/media/speech_source.py.txt
- fpl_vortex_core/src/fpl_vortex_core/player_math/minutes_coherence.py
- fpl_vortex_core/src/fpl_vortex_core/player_math/outcome_distribution.py

Previous commits:
- 218cb27 Refresh verified independent FPL archive [skip ci]
- 27c00bf Refresh verified independent FPL archive [skip ci]
- 2ea670d Archive selected FPL forecast and settled evaluation [skip ci]
- d95e0ad Publish provisional FPL metrics [skip ci]
- 731c8e9 Refresh verified independent FPL archive [skip ci]
- 9135f6f Refresh verified independent FPL archive [skip ci]
- b11de5f Archive selected FPL forecast and settled evaluation [skip ci]
- 124d7a8 Publish provisional FPL metrics [skip ci]
<!-- /AUTO -->
