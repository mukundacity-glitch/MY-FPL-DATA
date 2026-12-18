# Versioned mathematical data bank — scope and migration contract

Status: proposed, no runtime activation. Baseline main f65721874851dd78575a3113a39f033e602c915f.
Owner direction: MY-FPL-DATA is the shared bank for observations, reusable mathematics,
forecast editions, evaluation evidence and canonical presentation settings. A single
selected research profile is an available product, not a mandatory model for all consumers.
This proposal supersedes the single-engine-only *direction* in older documents after
approval; it does not retire a branch, change an existing reader or rewrite historical receipts.

## Preserve exact identities

| Component | Existing evidence | Status |
| --- | --- | --- |
| Player xPts, xMins, DEFCON | VORTEX-V3-LIVE-ROLE-VERIFIED-DEFCON; master.calculate_predictions, publishing/current_predictions.py | Live draft edition, not a universal production replacement |
| Team goals | VORTEX-V2-PHASE3-COMPONENT-TOTAL-GOAL-LAMBDA | Selected research profile |
| Match probabilities | VORTEX-V1-PHASE4-BASELINE-POISSON | Selected research profile; calibration comparison pending |
| Team FDR | VORTEX-V1-PHASE4-POISSON-CS-FDR | Selected research profile; not identical by assumption to fpl-site incumbent |
| Original WC/FH | original_wc_fh_notebook, adapters/original_freehit_acquisition.py | Generic draft decisions; no manager-state recommendation implied |
| Day 1/2/3 and website TypeScript | configs/model_registry.yaml; legacy_benchmarks/v1/archive_index.json; fpl_vortex_core/docs/internal_math_inventory.md | Retained originals and partial parity evidence |
| Website portable estimates and other V4/V5 sources | fpl-site application and upstream consumer sources | Exact model IDs, source and dependency parity must be established before import; do not invent a version label |
| Official scoring | contracts/fpl_scoring.py | Season-specific independent shared rules |
| Graphics and narration | design_system/premium_4k; configs/voice_narration.yaml | Existing canonical settings unchanged |

The current receipt at baseline records a 2026-12-17T13:14:20.757577+00:00
calculation for GW16–38 with 15,709 player-fixture rows, 15,709 player-gameweek
rows, 683 player-horizon rows and 230 team fixtures. These are evidence of
one historical execution, not a freshness guarantee or accuracy comparison.

## Consumer dependency inventory (initial, not exhaustive)

| Consumer | Read-only evidence | Migration consequence |
| --- | --- | --- |
| fpl-site | App uses its own canonical main FDR feed and portable player estimates | Do not alter active FDR or expose private forecast artifacts in public files/logs; benchmark advanced player math first |
| Day 1 | FPL-VORTEX-YOUTUBE-POST/day1_math/README.md pins 5a268e9962afeadc0bf49a54e315df16848d2bec | Preserve its original renderer and model; copied kernels do not establish live parity |
| Day 3 | FPL-VORTEX-YOUTUBE-POST/day3/profile.py and day3/sources/README.md | Pinned reference plus original Drive notebook; verify actual production input chain |
| Day 2, FDR, WC/FH | Source inventory in fpl_vortex_core/docs/internal_math_inventory.md | Actual deployment wiring and model parity still need auditing |
| Telegram | Telegram-Bot/docs/my-fpl-data.md and vortex/my_fpl_data/current.py | Reader expects Actions artifact and assumes upstream public; private read authorization, freshness and fallback behavior need verification |
| X | Vortexnews-bot-Xpost/src/fpl_feed.py copies an official-data analysis helper | Do not assume X uses advanced forecasts; inspect remaining call sites |
| Shorts, Discord | No complete dependency proof yet | Read-only inventory before migration |

## First interface: explicit selection

Consumers may use the new opt-in local reader, AFTER obtaining a complete authorized
edition through the existing download path. From the repository root:

```python
from consumer.model_selection import validate_model_edition
from consumer.verify_forecast import stamp

receipt = validate_model_edition(
    local_edition,
    expected_models={
        "player_forecast": "VORTEX-V3-LIVE-ROLE-VERIFIED-DEFCON",
    },
    season=expected_season,
    gameweek=official_target_gameweek,
    deadline=stamp(official_deadline),
)
```

It reuses the existing validation and then requires exact model identities.
An unsupported or mismatched request fails rather than switching to another
model. This interface does not yet discover or generate alternative editions,
does not change the existing current.py CLI, and does not authorize a draft for
production. It is not a new mathematical formula.

## Storage contract for future separate editions

Use an immutable identity consisting of season, model/component ID, model
revision/config digest, target gameweek, information cutoff, calculated timestamp,
source hashes and content digest. Keep observed data, forecasts and settlements
separate. Preserve each model's original units, decision constraints, missingness
and time cutoff. Keep research and release scope explicit. No averaging, model
substitution, auto-promotion, forced migration, deletion or relabeling of old
forecasts. Archive each model independently after validating the source and rights.

Compare on identical pre-deadline inputs and chronological held-out gameweeks;
report xPts MAE/RMSE, xMins MAE, probability calibration/Brier scores, coverage
and appropriate decision regret. Preserve incumbent models until a consumer-specific
comparison and release are approved. Use only genuinely archived pre-deadline
forecasts; never reconstruct them from outcomes and claim backtest parity.

## Release sequence and constraints

1. Restore private compute or obtain an authorized free private execution path.
2. Verify exact V3/V4/V5 source identities, dependency coverage and baseline
   tests; preserve outstanding PRs and legacy branches.
3. Implement separate model-scoped editions and readers incrementally.
4. Compare each selected component with the corresponding incumbent.
5. Migrate one consumer at a time, first in nonpublishing shadow mode; require
   explicit approval and production verification. No public disclosure of private
   source, forecast artifacts, logs or credentials.
6. Keep publishing schedules, graphics and existing formulas unchanged until
   the corresponding migration is validated.

Current private hosted-runner restriction prevents full repository CI. No new
compute spend, schedule change, model selection or external publishing is approved
by this proposal. Existing open PRs #2, #3, #5, #6, #13, #14 and #24 are preserved;
review their overlapping direction before merge. No changes to other repositories.
