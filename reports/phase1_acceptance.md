# Phase 1 acceptance checklist

Only the MY-FPL-DATA Phase 1 branch may be changed. This report distinguishes
numerical parity, statistical superiority, and fresh release readiness.

| Checkpoint | Evidence | Remaining gate |
| --- | --- | --- |
| **1A · Math and accuracy** | Original V3 parity on 3,395 player-fixture rows, verified 10-GW Wildcard with caller budget, independent historical team and player evaluations, and a new matched-input player comparator. | The overlapping Dec 7 Day 1 and Dec 8 V3 rows did not use the same frozen data and have no settled upcoming targets. Do not use them to rank the models. Original FPL-FDR remains the fixture-model reference; no challenger promoted. Live V3 recomputation and genuine matched manager decision histories remain unverified. |
| **1B · Data and publisher** | Independent point-in-time archives and content-addressed JSON/Parquet. Tested two real historical shadow editions through an atomic switch, read-back and rollback. The current comparison produces typed team, player and generic Free Hit tables. | No complete current **selected-model** player/decision export. The independent comparison is not a fallback. |
| **1C · Narration** | The pinned WC-FH notebook specifies Ryan at +7% / +0 Hz by default and +16% / +4 Hz in selected animated scenes, 48 kHz stereo PCM, and 8% background music gain (not voice volume). Two short private pilots were checked. | Full-length processed-audio synchronization and render parity remain open. The existing render/audio release gate stays closed; this checkpoint did not call a speech provider or publish media. |
| **1D · Graphics** | Seven reusable 4K layout contracts use canonical brand/FDR colors and the existing fonts, heading sizes and safe margins. Checks cover geometry and palette; no production media was reused. | Actual consumer renders and mobile/vertical testing are deferred to each authorized migration. |
| **1E · Current end-to-end** | One command checked both paths against the same official capture. The fresh research comparison round-tripped **160 team-fixture, 679 player-gameweek, and 15 decision rows**. | **Blocked:** old selected roster differed from the official capture; complete V3 generation and verified selected decisions are missing. No production release or Phase 2 migration. |

[Architecture and readiness command](../fpl_vortex_core/docs/master_layout.md) ·
[Fresh readiness receipt](../historical_evidence/phase1_validation/phase1_fresh_readiness_dec09.json) ·
[Selected mathematical replay](../historical_evidence/phase1_validation/gw15_selected_v3_math_replay.json) ·
[Ten-gameweek Wildcard replay](../historical_evidence/phase1_validation/wildcard_ten_gameweek_replay.json)


### Verified selected-edition decision export

The frozen selected V3 edition now has a [typed decision receipt](../historical_evidence/phase1_validation/selected_v3_decision_tables_receipt.json).
It covers one **generic Free Hit draft** and five **fixed-squad lineup** calculations:
six plans and 90 player-pick rows. Every XI, captain, vice and ordered bench
reconciles against the selected edition. The read contract rejects the wrong
roster or edition, unsupported horizons, and damaged JSON/Parquet.

This is a separate result from the fresh research comparison. It verifies
the decision export against the actual selected model, but only for the
archived edition. It does not say that the Free Hit persists into later
gameweeks, infer anyone's real squad, or recommend transfers, Bench Boost
or Triple Captain without authenticated manager state.


### Narration alignment evidence

The two retained private Ryan pilots were decoded and independently
compared with their source narration WAVs. Each of six voiced windows
had an estimated 0 ms lag, with correlation at least 0.99983 at the test
resolution; the audio and video stream start times also matched.
[Measured pilot receipt](../historical_evidence/phase1_validation/ryan_pilot_mux_sync.json).

Full-length acceptance requires a matching source narration, final muxed
video and scene/timing evidence from the **same** authorized long render.
Short pilots, the notebook settings and a final video alone cannot establish
that. No new speech was synthesized or shared.


### Selected V3 headless input components

The original Day 3 team-prior and current-signal functions are available
without a notebook runner. A current official club roster and the prior
season's roster reproduced all 20 archived team contexts across 360
non-timestamp fields. This is roster-context parity, not current team
strength or squad-news parity. See [the team input evidence](day3_team_prior_evidence.md).

The original player per-90 npxG, xA, penalty xG and saves estimator is also
available as an isolated, cutoff-checked function. The direct original
notebook comparison covers the estimator and its priors, not the live
Phase 10 feature graph. Missing shot inputs are errors rather than zero
penalties. Official role evidence, club context and these isolated math
stages are not a complete fresh selected forecast; availability features,
bonus inputs and the joined fixture-level feature graph must still be
verified together on one pre-deadline edition.


The [two-season control](../historical_evidence/phase1_validation/day3_rates_source_diagnostic.json)
pinned all 52 weekly shot files and covered 520 league fixtures. It did not
match the original weighted minutes for 409 players. The identity join also
excluded 441 shots, including four penalties, across that wider dataset.

**The original archived player-rate input scope is now verified.** Restricting
that exact comparison to 2026/27 GW1–14 reproduced all six fields for all 679
players (4,074 comparisons), with the largest absolute difference
2.28e-13 in effective minutes. See the [paired scope receipt](../historical_evidence/phase1_validation/day3_rates_source_scope.json).
The wider run is a sensitivity control, not an unexplained parity failure.
The observed scope applies to this archived edition only; it is not proof of
a universal production setting, of a fresh V3 forecast, or of the remaining
fixture, BPS and availability joins. The production gate remains closed.
