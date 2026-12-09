# Data index · by season and gameweek

[Latest files](../README.md#latest-downloads) · [Field dictionary](../DATA_DICTIONARY.md) · [Consumer catalog](../configs/consumer_exports.json)

## 2026/27

| Dataset | Coverage and location |
| --- | --- |
| Settled historical player data | [GW01–03](../historical_data/fpl_core/player_gameweeks_268c38a/2026-2027-GW01-03.json) · [GW04–06](../historical_data/fpl_core/player_gameweeks_268c38a/2026-2027-GW04-06.json) · [GW07–09](../historical_data/fpl_core/player_gameweeks_268c38a/2026-2027-GW07-09.json) · [GW10–12](../historical_data/fpl_core/player_gameweeks_268c38a/2026-2027-GW10-12.json) · [GW13–14](../historical_data/fpl_core/player_gameweeks_268c38a/2026-2027-GW13-14.json) |
| Latest official player statistics | [JSON.gz](../exports/player_statistics/latest.json.gz) · [receipt](../exports/player_statistics/receipt.json). The receipt shows which rounds have now settled. |
| Latest official club statistics | [CSV](../exports/team_statistics/latest.csv) · [JSON](../exports/team_statistics/latest.json) |
| Observed team xG | [Pinned GW01–14 observations](../historical_data/team_xg/2026-27-gw01-14.json). Additional rounds require verified observed xG. |
| Upcoming fixture forecasts | [Remaining-season JSON.gz](../exports/remaining_season/latest.json.gz) · [receipt](../exports/remaining_season/receipt.json). Rolling target through GW38; see the receipt for the first forecast gameweek. |
| Forecast checks | [GW14 forecast vs final results](../historical_evidence/fdr_gw14_paired_score.json) · [GW4–14 reconstruction](../historical_evidence/core_replay/team_results.json). These are different kinds of evidence. |

## 2025/26

Full settled player-gameweek archive, available in smaller chunks for browsing:

- [GW01–03](../historical_data/fpl_core/player_gameweeks_268c38a/2025-2026-GW01-03.json) · [GW04–06](../historical_data/fpl_core/player_gameweeks_268c38a/2025-2026-GW04-06.json) · [GW07–09](../historical_data/fpl_core/player_gameweeks_268c38a/2025-2026-GW07-09.json)
- [GW10–12](../historical_data/fpl_core/player_gameweeks_268c38a/2025-2026-GW10-12.json) · [GW13–15](../historical_data/fpl_core/player_gameweeks_268c38a/2025-2026-GW13-15.json) · [GW16–18](../historical_data/fpl_core/player_gameweeks_268c38a/2025-2026-GW16-18.json)
- [GW19–21](../historical_data/fpl_core/player_gameweeks_268c38a/2025-2026-GW19-21.json) · [GW22–24](../historical_data/fpl_core/player_gameweeks_268c38a/2025-2026-GW22-24.json) · [GW25–27](../historical_data/fpl_core/player_gameweeks_268c38a/2025-2026-GW25-27.json)
- [GW28–30](../historical_data/fpl_core/player_gameweeks_268c38a/2025-2026-GW28-30.json) · [GW31–33](../historical_data/fpl_core/player_gameweeks_268c38a/2025-2026-GW31-33.json) · [GW34–36](../historical_data/fpl_core/player_gameweeks_268c38a/2025-2026-GW34-36.json) · [GW37–38](../historical_data/fpl_core/player_gameweeks_268c38a/2025-2026-GW37-38.json)

[Shared player archive source and field notes](../historical_data/fpl_core/player_gameweeks_268c38a/README.md) · [Source manifest](../historical_data/fpl_core/player_gameweeks_268c38a/manifest.json)

## Earlier seasons and benchmarks

- [2016/17–2025/26 team outcomes](../historical_evidence/phase1_validation/openfootball_team_outcomes.json.gz) · [source pins](../historical_evidence/phase1_validation/openfootball_source_pins.json) · [team-model audit](../reports/fpl_forecast_independent_audit.md). This warehouse is team outcomes, not older player forecasts.
- [Vaastav’s historical player dataset](https://github.com/vaastav/Fantasy-Premier-League) is an external **reference**, not mirrored here or used as a live feed. Older seasons can extend future backtests after provenance and data-rights review. Do not use its same-GW `xP` column as a pre-deadline feature: the maintainer warns about lookahead.
- [Original model benchmarks](../legacy_benchmarks/) · [Forecast archive guide](../forecast_archive/README.md) · [Phase 1 acceptance](../reports/phase1_acceptance.md).
