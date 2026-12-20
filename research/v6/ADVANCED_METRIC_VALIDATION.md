# Vortex Math P0 probability and consumer checks

## Archived forecast evidence

The GW15 analytical edition from December 11 and the original return-distribution edition from December 8 both covered 679 matched player gameweeks and ten settled fixtures. The evaluator verified receipts, pre-deadline timestamps, fixture identities and official outcomes. The original probability files matched the SHA-256 pins in the master research receipt.

| Edition | Metric | Mean probability | Observed rate | Brier | Log loss |
|---|---|---:|---:|---:|---:|
| December 11 analytical | At least one start | 32.47% | 32.40% | 0.08894 | 0.47809 |
| December 8 original | At least one start | 30.47% | 32.40% | 0.09021 | 0.88082 |
| December 8 original | At least 10 FPL points | 1.53% | 2.65% | 0.02521 | 0.14561 |
| December 8 original | At least 15 FPL points | 0.15% | 0.29% | 0.00292 | 0.01658 |

The original inclusive P10–P90 interval contained 90.57% of the observed scores. Discrete scores and tied quantiles affect this coverage. There were 18 returns of at least 10 points and two of at least 15 points. Both editions predict the same gameweek at different lead times. These diagnostics cover one settled round, so estimating calibration or making a release decision requires more independently settled origins. The analytical edition has no haul fields. Neither edition establishes the calibration of squad-level covariance.

To reproduce, use the analytical forecast and receipt in `exports/topic3_current` at commit `99bbd5471c3224e43cb50a55d90f6d82e8aa65b6`. Use the settled evidence and receipt in `independent_data/archive` at commit `1f1b4d1d93526e71b0f4cff01a5e242b2757afc5`. The optional original files correspond to the snapshot and hashes in [the master research receipt](../../historical_evidence/phase1_validation/master_v3_gw15_receipt.json).

```sh
python research/v6/check_advanced_metrics.py \
  current-predictions.json.gz receipt.json latest.json.gz status.json \
  --original manifest.json player_gameweek_forecast.json team_fdr.json \
  historical_evidence/phase1_validation/master_v3_gw15_receipt.json
```

## Website and FDR consumer checks

| Contract | Evidence | Remaining work |
|---|---|---|
| Website player and team metrics | The exact website preview head passed 32 targeted regressions. A live model status response verified 683 GW17 players from settled history through GW15. | Verify the interface and calibrated behavior of advanced probability fields against an approved release. |
| FDR standalone team forecasts | The scheduled producer computes team goals, score probabilities and attack and defence FDR in its [forecast pipeline](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/blob/68d18d79c680d8eda1bb9defc362b1dcc5a7d02b/fpl_fdr/pipeline.py). | Run both team model paths against one pinned edition. Reconcile fixture and club identities, venue, kickoff, probability units, continuous ratings and their presentation bands. |
| FDR market odds | The live website returned all ten GW17 market fixtures. The [market pipeline](https://github.com/mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/blob/68d18d79c680d8eda1bb9defc362b1dcc5a7d02b/fpl_fdr/market_board.py) fits market quotes to its own score distribution. | Preserve the market-derived inputs and comparison semantics during model migration. |

The research checks used website commit `1a94c4a5d1b44972e167c3ec7e79392414384fc5`. The production release gate remains off.
