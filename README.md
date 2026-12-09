# MY-FPL-DATA | FPL Vortex

The shared source for FPL Vortex player and club stats, fixture-model research, and the native 4K graphics standard. If you're connecting a content repo, start with the **[connection guide](consumer/README.md)** and the **[machine-readable catalog](consumer/consumer.json)**. You don't need to run the original analytics workflow to read shared data.

## Table of contents

1. [Find data and content](#find-data-and-content)
2. [Connect another repository](#connect-another-repository)
3. [Know what you can use](#know-what-you-can-use)
4. [Browse the model and archive](#browse-the-model-and-archive)
5. [Maintain the original workflow](#maintain-the-original-workflow)

## Find data and content

| Looking for | Start here | How to use it |
| --- | --- | --- |
| **Player data** | [Player field audit](https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/master-engine/phase-1-scaffold/reports/player_table_field_audit.md) · catalog ID `players` | Official FPL stats, minutes, xG/xA, DEFCON, prices, ownership and availability. Check the snapshot date and field coverage. |
| **Club data** | [Club field guide](https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/master-engine/phase-1-scaffold/reports/team_statistics_content.md) · `clubs` | JSON and CSV for all, home and away splits. Use complete observed fields; keep research projections separate. |
| **VORTEX FDR and fixture forecasts** | [FDR model notes](https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/master-engine/phase-1-scaffold/fpl_vortex_core/docs/fdr_shadow_status.md) · `fixtures_research` | VORTEX fixture difficulty is separate from official FPL ratings and bookmaker odds. This catalog export is for private review, not a replacement for your approved forecasts. |
| **Workbook views** | [Workbook field guide](https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/master-engine/phase-1-scaffold/reports/analytics_workbook_parity.md) · `workbook_review` | Private review only. Some views are blocked; never substitute a guess. |
| **4K design, fonts and colors** | [Premium 4K v2](design_system/premium_4k/README.md) · [rendering instructions](design_system/premium_4k/USAGE.md) | Pin the whole graphics folder for native 3840 × 2160 landscape slides. Existing 8K and portrait profiles are separate. |
| **Existing workbook and graphics** | [Workbook](output/FPL-Vortex.xlsx) · [Graphics and captions](output/Graphics/) | Generated output from the original workflow. Check freshness before reusing it; these are not the shared data interface. |

See the [data index](https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/master-engine/phase-1-scaffold/docs/DATA_INDEX.md) and [data dictionary](https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/master-engine/phase-1-scaffold/DATA_DICTIONARY.md) for the full map and field names.

## Connect another repository

1. Get read access to this private repository. Use an approved GitHub App token or a fine-grained token limited to **MY-FPL-DATA → Contents: Read**. Store it in the consumer repo as `FPL_DATA_READ_TOKEN`. Don't use the other repo's default GitHub Actions token or copy producer credentials.
2. Pin one reviewed `main` commit for `consumer/` and, if rendering, the entire `design_system/premium_4k/` directory. Use a separate checkout path, such as `shared-vortex`.
3. Follow the [copyable pull example](consumer/README.md#pull-a-snapshot). Pick products from the catalog, pass the target season and gameweek, and use a new output directory each run.
4. Read the results and `snapshot-lock.json` from that directory. Record the data and graphics commits with the render. If a required snapshot is stale or unavailable, stop that render rather than silently mixing data.

The data reader resolves the catalog's export branch once per run. It doesn't write to either repo or publish anything.

## Know what you can use

- **For content:** Read `players` and complete observed fields in `clubs` with the shared 4K profile.
- **For private review:** `fixtures_research` and `workbook_review` require explicit opt-in.
- **Not released by this connection:** fresh selected V3 predictions, complete V3 decision exports, and live bookmaker odds. Continue using your existing approved prediction source until a replacement is validated.
- Repo access is private. Read access and the connection guide don't grant permission to republish third-party material or activate a downstream workflow.

## Browse the model and archive

Most master-engine development and current export documentation live on the Phase 1 branch, not `main`.

- [Shared mathematics contract](https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/master-engine/phase-1-scaffold/fpl_vortex_core/docs/shared_math_contract.md) and [engine layout](https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/master-engine/phase-1-scaffold/fpl_vortex_core/docs/master_layout.md)
- [Model registry](https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/master-engine/phase-1-scaffold/configs/model_registry.yaml), [season scoring rules](https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/master-engine/phase-1-scaffold/configs/season_rules.yaml), and [narration settings](https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/master-engine/phase-1-scaffold/configs/voice_narration.yaml)
- [Model tests, validation and release status](https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/master-engine/phase-1-scaffold/fpl_vortex_core/docs/phase1_status.md) and [research reports](https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/master-engine/phase-1-scaffold/reports/README.md)
- [Independent historical archive](independent_data/README.md)

## Maintain the original workflow

For maintainers only: [original analytics operations, authorization, and delivery verification](docs/original-analytics-operations.md). Consumers do not need these credentials or jobs. This guide changes no workflow or schedule.
