# Vortex minutes and shot-volume challenger

**Decision: retain the incumbents.** The minutes challenger improved appearance-state probabilities but did not pass point-error parity. Extra team shot volume worsened the paired holdout. Fresh GW15 role capture has a separate private shadow path; it does not reconstruct selected V3 or replace ordinary FPL xPts.

## Player minutes

The isolated candidate keeps a distribution for 0, 1–59 and 60+ minutes in a **single fixture**. Probabilities sum to one, and the expected minutes are the weighted mean of the three buckets. The candidate uses recent minutes with recency decay and a small pooled prior; the live research path optionally uses admitted official availability evidence. Missing/unconfirmed inputs stay null. The live adapter only emits a per-fixture value for a club with exactly one confirmed target fixture; blanks, doubles and pending fixtures stay unsupported rather than becoming false zeroes. No starts are inferred from minute buckets.

The archived replay compares on the same 7,270 player-GW rows from 11 held-out single-fixture rounds (2026/27 GW4–14). Hyperparameters were selected on 2025/26 only by 3-state log loss; the chosen values are decay 0.65 per past match and 0.5 prior weight. The baseline uses the existing role calculation's 0.85 weighting and unshrunk mean for xMins; the probability baseline is its 0.85 weighting with the same 0.5 probability smoothing. It is **not** the exact full selected Day 3 V3 system.

| Held-out measure (lower is better) | Baseline style | Challenger |
| --- | ---: | ---: |
| Three-state log loss | 0.6015 | 0.5872 |
| 60+ minutes Brier score | 0.1011 | 0.0972 |
| xMins MAE | 13.35 | 15.72 |
| xMins RMSE | 24.09 | 23.10 |

The paired gameweek-bootstrap intervals for baseline-minus-challenger are +0.0097 to +0.0194 for state log loss, +0.0028 to +0.0052 for 60+ Brier, and −2.58 to −2.20 minutes for MAE. RMSE penalizes large misses more than MAE; the model improved the former but worsened the latter. The challenger stays research-only. Evaluate the probability component in a future xPts/decision replay against unchanged incumbent minutes on identical **real** pre-deadline snapshots before changing production math.

## Team shot volume

Regularized Poisson benchmark with venue, six-match rolling goals and xG for/against versus the same design plus rolling total shots for/against. Fit once on 580 team sides from 2025/26. The independent 2026/27 holdout is 100 matches / 200 team sides (GW5–14). Earlier complete matches only; the match being predicted contributes only its goals as evaluation outcome.

| Held-out measure (lower is better) | Venue, goals and xG | Plus shots |
| --- | ---: | ---: |
| Poisson goal log loss | 1.4545 | 1.4750 |
| Goal RMSE | 1.1293 | 1.1538 |

The paired log-loss interval for base-minus-plus-shots was −0.0360 to −0.0019. Do not add total shot volume to the selected team model on this evidence. It does not rule out a later test of shot quality or pre-deadline lineup features. Neither this test nor its comparator is a rerun of the selected FDR model.

## Provenance and commands

- Outcomes derived from the previously archived [FPL-Core-Insights player gameweeks](../historical_data/fpl_core/player_gameweeks_268c38a) and [the same provider's pinned fixture snapshot](https://github.com/olbauday/FPL-Core-Insights/tree/268c38a3bf71f12c6fd8bc617e6a5f32ed0f91d2). The small [normalized calendar and outcome extract](../historical_evidence/phase1_validation/role_shot_calendar.json) lists source blob identities for all 52 CSVs and includes only model inputs/labels needed here. There is no copied code or data from the external tutorial.
- [Replay result and input hashes](../historical_evidence/phase1_validation/role_shot_challenger.json). Training looks only at earlier, fully single-fixture rounds whose last kickoff plus six hours is earlier than two hours before target first kickoff. This conservative timing proxy is not an official historical deadline or proof that the archive was available then. Archived news, latest pricing, market odds and post-target features are not used. Player identities are season-local; midseason club moves, absences, rotation context and exact publication times aren't identified from this aggregate archive. Coverage excludes missing target rows rather than imputing them. No gameweek aggregate is treated as a single fixture in blank/double rounds.
- The isolated live command uses the existing bracketed official source-capture policy. It is a separate scenario using the six recent same-club fixtures and the incumbent availability policy, not proof of historical end-to-end calibration. It makes no releases. The [actual GW15 receipt](../historical_evidence/phase1_validation/minutes_challenger_gw15_readiness.json) verified 679 unique players, 677 estimates across 10 fixtures, and two nulls for insufficient history; all output distributions and reachable minutes ranges were checked independently.

```sh
export PYTHONPATH=fpl_vortex_core/src:.
python -m fpl_vortex_core.benchmark.role_shot_replay \
  --archive historical_data/fpl_core/player_gameweeks_268c38a \
  --calendar historical_evidence/phase1_validation/role_shot_calendar.json \
  --output /tmp/vortex-role-shot-replay.json
python -m fpl_vortex_core.publishing.minutes_challenger_shadow \
  --output /tmp/vortex-minutes-private.json
python -m unittest discover -s fpl_vortex_core/tests -p test_minutes_challenger.py -v
```

No production workflows, formulas or consumer catalog were switched. The live selected Day 3 V3 feature graph (remaining availability/bonus and joined fixture features) and decision-quality benchmark remain independent release gates.
