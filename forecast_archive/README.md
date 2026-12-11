# Forecast archive

[Continuous shadow evidence](../historical_evidence/continuous_shadow/) records
versioned prediction and settlement receipts. Keep the original timestamps, source
hashes and model versions. A replay stays historical even if built again today.
Canonical bundle payloads are addressed by content digest, not checked in here.

## Selected live evaluation

The scheduled live master workflow now maintains one pre-deadline forecast per season/gameweek in `selected/`, updating it only with a later validated pre-deadline edition. Once the origin deadline passes, that edition is immutable. `settlements/` preserves checked official outcomes and source hashes. The evaluator scores complete 1/3/5/6/8/10-GW windows after every required round is officially finished and data-checked; changed fixtures or clubs, pending projections and missing players are counted rather than imputed. Reports under `reports/forecast_evaluation/` bind the selected archive, original forecast digest, engine commit, actual outcome hashes and forecast lead time. Results do not auto-promote models. This is a prospective accuracy ledger, not a fabricated historical backtest.
