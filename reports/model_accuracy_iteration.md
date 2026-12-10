# Systematic forecast update: what changed and what content may use

## Decision

| Stage | Current result | Downstream use |
| --- | --- | --- |
| Official observation exports | Existing player and club data catalog remains the consumer entry point. | Pull the official fields from one locked snapshot. Preserve coverage and freshness checks. |
| Day 3 bonus-point inputs | Fresh, verified 2026/27 GW1–14 BPS residual features now run headlessly. | Private engineering evidence only; not forecast bonus points. |
| Challenger minutes | 60+ minute probabilities improved in the historical test; exact-minute errors were mixed. | Research only; do not replace xMins or xPts. |
| Extra team shot volume | No improvement against the same goals+xG comparison. | Not added to FDR. |
| Complete fresh selected Day 3 V3 | Still gated: remaining availability/role features and coherent fixture-level join, then bonus simulation, selected output parity and decision replay. | Do not label research forecasts as released selected V3. |

Use the [main consumer catalog](https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/main/consumer/consumer.json) and its [pull guide](https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/main/consumer/README.md). There is no need to change an existing downstream workflow to read engineering evidence.

## Verified Day 3 BPS input parity

The original Day 3 2026/27 equations subtract the known BPS proxy from observed settled BPS. The remaining score is modeled with 0.85 gameweek decay, current-season position priors, a 12-effective-appearance shrinkage weight and bounded volatility. The BPS proxy's 1–60 appearance bracket is part of this specific pinned model; do not confuse it with regular FPL appearance points or reuse it in another season.

- A single bracketed official capture provided **9,267** player-gameweek rows covering **GW1–14**. It generated three BPS input values for each of **679** players: mean residual per 90, residual volatility and evidence reliability.
- Independent execution of only the pinned notebook's pure BPS proxy/profile region matched all **2,037** values (largest absolute difference about **5.33e−15**). The same values also matched the checksum-verified original GW15 frozen feature table. Missing, duplicate, future-round and cross-season BPS evidence is rejected.
- This validates one input component, **not** the joint fixture-level bonus simulation, full player forecasts, decision output, or live selected V3 release.

[Official source hashes and parity receipt](../historical_evidence/phase1_validation/day3_bps_gw15_readiness.json) · [Minutes and shot-volume tests](role_shot_challenger.md)

```sh
export PYTHONPATH=fpl_vortex_core/src:.
python -m fpl_vortex_core.publishing.day3_bps_shadow \
  --output /tmp/vortex-bps-features.json --receipt /tmp/vortex-bps-receipt.json
```

Optional reference compare: pass `--reference PATH` for the actual private GW15 frozen feature table. Its pinned digest and target gameweek are checked. The command never schedules or publishes any content.

## Edd Webster football analytics review

[The repository](https://github.com/eddwebster/football_analytics) is a useful bibliography and a set of studies, including shot-level [xG modeling notebooks](https://github.com/eddwebster/football_analytics/tree/master/notebooks/5_data_analysis_and_projects/xg_modeling). It is not a drop-in FPL availability, expected-minutes, or points model. No root license is declared; separately licensed bundled tools and each data provider have distinct terms. No data, scripts, notebook code, or private/provider-restricted assets were copied.

Shot **quality** by angle, location, body part and situation remains a reasonable later experiment if a rights-cleared, multi-season event feed is available. Provider xG is already used where it is verified, and raw shot counts failed the holdout here. Do not add a second xG model merely because the reference includes one. Compare incremental gain against the incumbent and validate the cutoffs before switching model inputs.
