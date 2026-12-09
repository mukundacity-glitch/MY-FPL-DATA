# MY-FPL-DATA · FPL Vortex Data Hub

Find the latest player stats, club tables, fixture forecasts, and historical gameweek files in one place. **This is the Phase 1 data branch.** The private research forecasts here are not live selected V3 output or a publishing system.

**Start here:** [Data by season and gameweek](docs/DATA_INDEX.md) · [Field dictionary](DATA_DICTIONARY.md) · [Pull from another repo](reports/pull_latest_fpl_data.md) · [V3 scope and readiness](reports/v3_player_context.md)

**Graphics:** [FPL VORTEX Master Design v2 — native 4K](design_system/premium_4k/README.md) · [Renderer and preflight](design_system/premium_4k/USAGE.md)

**Model updates:** [Accuracy trials, Day 3 bonus inputs, and use limits](reports/model_accuracy_iteration.md)

## Latest downloads

| What you need | Open the data | What it contains |
| --- | --- | --- |
| Player statistics | [JSON.gz](exports/player_statistics/latest.json.gz) · [receipt](exports/player_statistics/receipt.json) | Official player stats through settled gameweeks, plus current price, transfers and ownership |
| Club statistics | [CSV for content](exports/team_statistics/latest.csv) · [JSON for code](exports/team_statistics/latest.json) | All, home and away views; totals, per-match rates, recent form and next fixtures |
| Remaining-season forecasts | [JSON.gz](exports/remaining_season/latest.json.gz) · [receipt](exports/remaining_season/receipt.json) | Private fixture-based player and team projections through GW38 |
| Analytics workbook views | [JSON.gz](exports/workbook_views/latest.json.gz) · [status by tab](reports/analytics_workbook_parity.md) | Pull-ready data views, with blocked sections identified; no Google Sheet write |

**Which file should I use?** Use the club CSV for quick content tables, and JSON for code, ranks and coverage checks. A numeric zero is real; a null with **Partial**, **Not available**, or **Pending fixture** is not a zero.

## What refreshes

- Player, club and workbook views are scheduled **daily**. The fixture watch checks **hourly** for official schedule changes, with a daily forecast refresh when the schedule is unchanged. Use each file's generation timestamp, receipt and target deadline to verify the last successful refresh.
- Past gameweeks are official settled observations. Team xG coverage depends on the verified observed feed; the pinned archive covers GW1–14 of 2026/27. Forecast goals are never used to fill gaps in observed xG.
- The private forecast uses research kernels, not a fresh selected V3 run. Live effective ownership, bookmaker odds, haul probabilities and Top 100 views are not supplied by the mean-only forecast.

## Repository map

| Folder | Purpose |
| --- | --- |
| [exports/](exports/) | Current downloadable data for readers and authorized consumers |
| [historical_data/](historical_data/) | Season and gameweek archives with source manifests |
| [historical_evidence/](historical_evidence/) | Archived forecasts, final results, replay and benchmark evidence |
| [fpl_vortex_core/](fpl_vortex_core/) | Calculation, validation, and export code |
| [configs/](configs/) · [schemas/](schemas/) | Consumer catalog, model settings, promotion gates and forecast schema |
| [design_system/](design_system/) | Shared FPL visual settings and asset specifications |
| [reports/](reports/) · [docs/](docs/) | Coverage, operations, and verification notes |
| [legacy_benchmarks/](legacy_benchmarks/) | Preserved historical source code for parity and rollback |

## Use in another project

Read the [consumer catalog](configs/consumer_exports.json) and fetch the latest files from this branch using repository-contents read access. Resolve a single commit per pull and check freshness; don't bundle private exports into a public repo. The full setup is in the [consumer guide](reports/pull_latest_fpl_data.md).

The original Day 1 workbook and graphics workflow is separate. Its existing configuration, credential setup and verification steps are preserved in the [legacy operations guide](docs/legacy-analytics-operations.md).
