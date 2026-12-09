# Phase 1 acceptance checklist

Only the MY-FPL-DATA Phase 1 branch may be changed. This report distinguishes
numerical parity, statistical superiority, and fresh release readiness.

| Checkpoint | Evidence | Remaining gate |
| --- | --- | --- |
| **1A · Math and accuracy** | Original V3 parity on 3,395 player-fixture rows, verified 10-GW Wildcard with caller budget, independent historical team and player evaluations, and a new matched-input player comparator. | The overlapping Dec 7 Day 1 and Dec 8 V3 rows did not use the same frozen data and have no settled upcoming targets. Do not use them to rank the models. Original FPL-FDR remains the fixture-model reference; no challenger promoted. Live V3 recomputation and genuine matched manager decision histories remain unverified. |
| **1B · Data and publisher** | Independent point-in-time archives and content-addressed JSON/Parquet. Tested two real historical shadow editions through an atomic switch, read-back and rollback. The current comparison produces typed team, player and generic Free Hit tables. | No complete current **selected-model** player/decision export. The independent comparison is not a fallback. |
| **1C · Narration** | Keep exact WC-FH provider, profiles and synchronization settings. Inspect only approved private samples for output evidence. | Full production narration/render parity is a separate test; no provider call or production upload was triggered by this work. |
| **1D · Graphics** | Seven reusable 4K layout contracts use canonical brand/FDR colors and the existing fonts, heading sizes and safe margins. Checks cover geometry and palette; no production media was reused. | Actual consumer renders and mobile/vertical testing are deferred to each authorized migration. |
| **1E · Current end-to-end** | One command checked both paths against the same official capture. The fresh research comparison round-tripped **160 team-fixture, 679 player-gameweek, and 15 decision rows**. | **Blocked:** old selected roster differed from the official capture; complete V3 generation and verified selected decisions are missing. No production release or Phase 2 migration. |

[Architecture and readiness command](../fpl_vortex_core/docs/master_layout.md) ·
[Fresh readiness receipt](../historical_evidence/phase1_validation/phase1_fresh_readiness_dec09.json) ·
[Selected mathematical replay](../historical_evidence/phase1_validation/gw15_selected_v3_math_replay.json) ·
[Ten-gameweek Wildcard replay](../historical_evidence/phase1_validation/wildcard_ten_gameweek_replay.json)
