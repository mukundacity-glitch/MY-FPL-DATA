# One FPL DATA — current engine and retirement checklist

## Current source

- One selected live player and team engine: `fpl_vortex_core.publishing.current_predictions:run_live_pipeline`.
- Stable download: `python consumer/current.py --output ./current-fpl-data` (read-only Actions token).
- Current outputs: `metrics/` in the latest validated `vortex-forecast-edition` artifact from main. No version or legacy branch selection is required.
- The independent match archive maps the same forecast to its compatibility schema without recomputation.
- Historical evaluations, official observations, season rules and the selected mathematical functions must survive cleanup.

## Verified baseline — 2026-12-11

- Live run 48849425927: 679 players, 16,296 player-fixture predictions, 240 team fixtures, GW15–38, 70 metric files, 10-GW Wildcard and ten independent weekly XI checks.
- Live run 48850175630: forecast and first selected forecast archival succeeded.
- Independent archive run 48850970725: 140/140 verified historical fixtures, ten archive tests passed.
- Selected notebook functions were extracted and exact source parity was verified in PR 9. This establishes implementation parity, not superior historical prediction accuracy.

## Retirement conditions

| Item | Disposition |
| --- | --- |
| Superseded formulas and duplicate engines | Remove from the active tree only after source/dependency verification and full regression. Retain selected formulas. |
| Frozen plans | Historical only. Never use as live output. The old planning bytes remain pinned for evidence. |
| Legacy source archive | Reference-only; currently needed by independent replay tests and shared-contract checks. Verify those references before relocating or removing source files. |
| Old observation branch | Still used by master-data-refresh.yml and both observation catalogs. Do not delete while these dependencies exist. |
| Original graphics workflow | Still owns a separate Telegram delivery path; authorization has failed. Do not retire its delivery responsibilities without an independently verified replacement or explicit decision to discontinue that service. |
| Historical match/player observations and backtesting results | Preserve, including source receipts and immutable pre-deadline forecast evidence. |
| Other branches | Retain open-PR branches and references used by existing readers. Delete only dependency-verified obsolete branches with a recoverable baseline. |

The additional isolation CI test removes the archived math tree and dated planning directory from the temporary runner checkout before invoking the live forecast. It never deletes repository evidence or publishes content. A passing result establishes that the selected live execution does not need those directories, not that every replay or compatibility path is free of dependencies.

The current live engine remains a private validated forecast interface; there is no downstream activation, automatic model promotion, or claim of flawless prediction accuracy. EO and personalized transfers retain their separate verified-input requirements.
