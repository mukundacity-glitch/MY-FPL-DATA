# Phase 1 internal mathematical inventory

Scope: read-only source inventory for model selection; not a release or promotion receipt.
For the v1 archive, recomputing Git blob IDs from local bytes for every entry in
`legacy_benchmarks/v1/archive_index.json` matched **130/130**. There are **121 unique
blobs**. The index includes source receipts and configuration, not 130 models.
The paths comprise 56 website, 56 YouTube, 10 MY-FPL-DATA, 4 notebooks/receipt,
1 agent and 3 top-level manifests/receipts. This check proves retained byte identity
to the index, not that every upstream formula has been discovered. No re-extraction
or deletion was necessary for those files.

Nine website pairs are byte-identical across `website/site/model/` and
`website/src/lib/repoModel/`: forecastBenchmark, forecastScience, lineup, minutes,
playerModel, probability, seasonRules, strategyEngine and xpts (all .ts). Keep both
references for provenance; count each pair once in component selection.

| Source | Preserved reference and executable evidence | Not certified by this evidence |
|---|---|---|
| Day 1 | youtube/1_final_day1.py; original_day1, day1_squad and day1_v22_verified_replay adapters | Day 1 V2.2 replay is not proof of regenerating the newer Day 3 V3 player package. |
| Day 2 | notebooks/DAY2_source.ipynb; original_day2, day2_case, day2_fixture_quality and day2_risk adapters | Establish FSE identity with the actual producer before substituting any fixture score; distinguish fixture-count and gameweek horizons. |
| Day 3 | notebooks/DAY3_source.ipynb, youtube/day3, agent/models/day3_fixture_forecast.py; original_day3 and original_shared_return_replay | Exported V3 forecasts are not end-to-end reproduction; unresolved role-conditioned inputs cannot be inferred from settled outcomes. |
| WC/FH | notebooks/WC_FH_source.ipynb, youtube/wc_fh; original_freehit_acquisition, original_wildcard_acquisition and original_wcfh_plan | Real Free Hit test used website projections. Require original same-origin forecasts/starting conditions for entire optimizer comparison; six-week Wildcard synthetic checks do not provide that evidence. |
| Website | website/ TypeScript archive; original_website and website_chip_opportunities | Selected kernels checked, not blanket parity of the entire strategy and Monte Carlo engine. |
| FDR | youtube/fpl_fdr/ includes strength, odds, temporal, forward, probabilities, research and configuration; fdr_archive, fdr_planner and fdr_blend | Historical replay and raw challengers are not interchangeable with the full original odds-conditioned model. |
| xG-DEFCON and Shorts | youtube/xg_defcon_pipeline.py, youtube/xg_defcon_shorts.py; xg_defcon_observed | Observed contribution/attack analytics do not establish forecasting parity. Underlying original notebook and exhaustive Shorts formulas remain unverified; the v1 index has no dedicated Shorts-repository root. |
| MY-FPL-DATA | my_fpl_data/ includes original runner, forecast wrapper, fixture, accuracy, independent data, price and dashboard code | Source preservation is not an independent accuracy assessment; normalized identities, season rule versions and information cutoffs must match before comparing any candidate. |

Integration entry point: `fpl_vortex_core/src/fpl_vortex_core/master.py`.
For comparison and rollback, retain each original identifier, pinned bytes and source
receipt. Mark uncovered components as unresolved, not silently superseded. Compare
internal and permitted external candidates only on identical dated inputs, settled
labels, season scoring, forecast horizons and chronological held-out folds. Retain
incumbents absent qualifying evidence. The archive count alone does not make Gate A
complete or authorize challenger promotion or downstream publishing.
