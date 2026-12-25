# Handoff: read first, keep current

## Goal (owner's words, summarised)
This repo is the one maths hub for FPL. It is not an app. Other repos read the data they need from it.
It should refresh every Gameweek, improve from results, and support rank-aware advice.

## Naming rule
To the owner, call it "FPL Data". Never talk about V1, V2 ... V6.

## Status (2026-12-25)
- Minutes probabilities are repaired centrally so published rows satisfy `0 <= p(60+) <= p(start) <= p(appear) <= 1` and coherent expected-minutes bounds.
- After a minutes repair, analytical xPts are reconciled: appearance points = p(appear)+p(60+), clean-sheet eligibility follows p(60+), and attacking/bonus/DEFCON components scale with repaired minutes.
- Published rows carry model-implied outcome distributions.
- Hub modules cover personalized transfers, two-half chips, rank-tier EO with ownership-curve fallback, and an optional offline market-odds blend that stays off unless a snapshot is supplied.
- Freshness policy retains the last verified edition until the deadline with a `STALE_EDITION` diagnostic.
- Calibration remains off. Only GW15 and GW16 have paired selected live forecasts and settlements.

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
- Live bookmaker blending is optional and unused by default. There is no live odds feed in the consumer contract.

## Forecast review (2026-12-25)
- GW15-16: points error beat simple averages. Too few weeks to change the maths.
- `reports/calibration_availability.json` records the inventory and a GW15-fit / GW16-holdout diagnostic. No correction is applied.
- Website research forecasts for GW10-14 are a different model family and are excluded from live-hub calibration.
- Official GW1-14 settlements exist, but there is no matching selected live pre-deadline forecast archive.

## Market odds
- Live forecast does not blend bookmaker odds. Status is explicit: `not_used`.
- Catalog branch has GW16 closing comparison 10/10 and GW17 pre-deadline coverage 10/10, last observed 2026-12-24 15:36 UTC from Football-Data.co.uk.
- Those files are comparison products. They are not live xPts inputs.
- Original analytics odds capture is optional and needs `ODDS_API_KEY`. Missing key is reported, not silently replaced.

## Auto-update loop
- Live forecast last succeeded 2026-12-25 06:09 UTC. The 12:17 UTC schedule had not appeared by 13:16 UTC.
- After each live forecast, settled weeks are archived and scored. The evaluation job now also refreshes the accuracy ledger and calibration report.
- Calibration stays diagnostic until 6+ scored Gameweeks, with GW15 fit / GW16 hold-out only.
- Graphics refresh is failing because Google OAuth secrets are missing. That is a credential gap, not a silent odds fallback.

## Next step
Merge PR #49 after CI is green. After 6+ scored Gameweeks, trial calibration on a hold-out week. Ask the owner for team ID, selling prices, bank and chips before running a personalized transfer plan. Restore Google OAuth secrets if graphics publishing should resume.

## Auto log
<!-- AUTO -->
Updated: 2026-12-25 13:12 UTC on `cursor/fpl-data-hub-upgrade-35e1`

Files in this commit:
- .githooks/pre-commit

Previous commits:
- 728d6bb Upgrade FPL Data hub for coherent forecasts and live decisions
- 218cb27 Refresh verified independent FPL archive [skip ci]
<!-- /AUTO -->
