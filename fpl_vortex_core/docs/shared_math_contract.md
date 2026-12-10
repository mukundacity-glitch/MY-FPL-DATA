# MY-FPL-DATA shared math and data

This repository is the home for season-specific FPL scoring, forecast model
adapters and data contracts. The Phase 1 branch is isolated. The original
consumers have not switched to it. Do not treat the shadow exports below as an
active production replacement.

## What a consumer can read

| Data | Entry point | Availability |
|---|---|---|
| Credited 2026/27 player-fixture scoring | `fpl_vortex_core.contracts.fpl_scoring.score_fixture` | Tested against 9,267 actual player-fixture records. Call once per fixture, including doubles. |
| Captaincy, chips and transfer deductions | `fpl_vortex_core.contracts.fpl_scoring.score_manager_picks` | Takes a legal post-auto-substitution XI and official gameweek outcomes. Does not infer chip eligibility, price changes, or squad history. |
| Settled fixtures, players, clubs and outcomes | `fpl_vortex_core.publishing.settlement_bundle.verify_settlement` | Immutable JSON and typed Parquet. Takes a matching source SHA-256. The player dimensions are as-of the archive capture, not historical roster assignments. |
| Team expected goals, clean sheets and fixture difficulty | `fpl_vortex_core.publishing.bundle.verify_bundle` on bundles written by `export_fdr_horizons` | Fixture-level coverage plus 1/3/5/6/8-gameweek research totals. Includes incomplete-schedule flags. |
| Original V3 player forecasts | `fpl_vortex_core.publishing.day1_v3_archive.read_bundle` | Provenance-bound fixture xPts, xMins, xG/xA, probabilities and quantiles; GW15 weekly totals; 3/5-week totals. Archived V3, not a live API or proof that the full upstream generator runs in this repo. |
| Current official-feed website-kernel comparison | `fpl_vortex_core.publishing.player_estimates_shadow.build_player_estimates` | Mean xPts and xMins only; no quantiles are inferred. |
| Working legacy and incumbent math | `fpl_vortex_core.adapters` and the original versioned sources | Exact parity scope for each adapter is in [the status report](phase1_status.md). Don't use one adapter's predictions as another's without evidence that their models are the same. |
| WC/FH research lineup | `fpl_vortex_core.publishing.decision_shadow.build_decision` | Legal one-round draft with xPts, XI, bench, captain and vice. It is not a user's transfer or chip recommendation. |

For each export, preserve the season, target gameweek and deadline, the source
SHA-256, the exact model identity and the content digest. The
`fpl_vortex_core.contracts.shared_bundle.shared_manifest` digest identifies the
code/configuration used by the shared engine. Historical evidence has its
original digest; don't recompute and relabel it after changing the engine.

## Read an immutable export from a consumer

Install or check out this package from an explicitly pinned revision and use
the paths to the local artifacts provisioned to that consumer. No GitHub
branch, Drive location, secret, workflow or public API is implicitly required
by the readers.

```python
from fpl_vortex_core.publishing.day1_v3_archive import read_bundle
from fpl_vortex_core.publishing.settlement_bundle import verify_settlement

archived = read_bundle(local_v3_bundle, expected_sha256=recorded_content_digest)
player_fixtures = archived["tables"]["player_fixture"]
actuals = verify_settlement(local_settlement_bundle, expected_source_sha256=recorded_source_digest)
official_points = actuals["tables"]["player_fixture_outcomes"]
```

Archived input probabilities are not outcomes. Keep analytical xPts
(`analytical_xpts`) separate from simulation means (`return_mc_mean`). Do not
add percentiles between fixtures to invent gameweek or horizon risk. Leave
unverified horizon quantiles, manager-state decisions and missing statistics
null. Track provenance by explicit season, gameweek, fixture ID and player ID.
The settlement data can be used for scoring or chronological validation; it
cannot fill pre-deadline historical features.

Readiness for live downstream use is a separate gate: validate the current
consumer's required models and input sources, reject stale and mixed editions,
then migrate that consumer explicitly. No consumer should silently replace a
missing current verified package with past figures or a research model.

## Single selected Master Engine

New consumers should start with the **single** versioned read contract
`fpl_vortex_core.master.read(path, expected_sha256=...)`. It verifies the
content-addressed JSON and every typed Parquet table. It returns one selected
Vortex snapshot; readers do not select or substitute local model formulas.

The current shadow profile uses the owner’s original **Day 3 V3** player
forecasts and their matching Vortex team goal, FDR and probability stages.
It checks the precise common fixture-generation timestamp and official
deadline. The selected player projections feed the original WC/FH Free Hit
solver. Captaincy, chip multipliers and transfer deductions are available
through the same season-specific rules. An untouched internal V2.2 Day 1
pipeline and other models remain comparison/rollback references, not fallback
paths. These choices are engineering defaults for a coherent shadow run, not
claims of statistical superiority or permission to upgrade production.

A separate [external data audit](external_data_audit.md) and
[external mathematical code audit](external_math_audit.md) describe rights
and candidate methods. [Internal inventory](internal_math_inventory.md)
lists what is already preserved and what still lacks dependency or parity
evidence. No external challenger can replace an incumbent merely by being
available. For data-only historical research, the OpenFootball warehouse
contains final team match results, not FPL player points, odds, availability
or authoritative historical deadlines.

### Saved presentation settings (no media generation)

The settings are portable configuration, not media or publishing approval.
From the root, run:

```bash
PYTHONPATH=fpl_vortex_core/src python -m fpl_vortex_core.contracts.presentation
```

The command returns a digested JSON document with the saved FDR palette,
cascading font families, native 4K title/section/card/table/caption sizes
(100/72/54/44/36 px), safe zones and exact narration profiles. The existing
design and voice source files remain the only values to edit; the bundle
reads both rather than duplicating them. This command never contacts a
voice provider or changes another repo. When a consumer is explicitly
migrated, its own GitHub workflow can generate audio using the chosen shared
profile; Phase 1 records settings only. Native 4K sizes are not an approval
of text size/layout in 9:16 formats.
