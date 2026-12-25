# FPL Data

## FPL Data — mandatory architecture and release status

FPL Data is the independent product name and intended sole mathematical source for every integrated consumer. [Single-source policy](docs/FPL_DATA_POLICY.md) · [Protected archive](ARCHIVE.md) · [Machine-readable engine policy](consumer/engine-policy.json). Existing approved workflows remain unchanged until their validated migration. After cutover, no parallel forecast calculation or silent fallback is permitted. Continue independent validated work on failure and explicitly report affected values; correct mathematical defects centrally. This documentation does not change schedules or publishing. FPL Data is not the official Fantasy Premier League service; the official FPL API is an external input source.

## Current mathematical data hub

One selected live engine. One verified forecast edition. All player and team predictions through GW38. The live engine regenerates every six hours and after relevant source changes. Use the [latest successful main forecast run](https://github.com/mukundacity-glitch/MY-FPL-DATA/actions/workflows/live-math-forecast.yml) and its `vortex-forecast-edition` artifact, or download it with:

```sh
# Set FPL_DATA_READ_TOKEN with MY-FPL-DATA Actions: Read access.
python consumer/current.py --output ./current-fpl-data
```

Open the `metrics/` directory for xPts, xMins, xG, xA, xGI, FDR, clean sheets, DEFCON points/probability/contributions, starting and appearance probabilities, outcome quantiles and haul probabilities, ownership, captaincy and differential rankings, plus generic Free Hit, Wildcard, lineup, chip-timing, projected effective ownership and rank-aware captaincy views. JSON, CSV and Parquet are derived from the same mathematical tables, never separate predictions. Read [the stable catalog](consumer/consumer.json) for exact filenames. Forecasts remain private validated drafts; this does not activate publication or promote a new model. Observed field effective ownership still needs a verified sample. Personalized transfers need manager state: squad, selling prices, bank, free transfers and chips. If a refresh is late, keep the last verified edition until the deadline and mark it stale rather than blanking forecasts after 8 hours.

The following older observation and graphics interfaces remain solely for compatibility while their dependencies are verified. They are not the current mathematical engine.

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
| **Player data** | [Player field audit](reports/player_table_field_audit.md) · catalog ID `players` | Official FPL stats, minutes, xG/xA, DEFCON, prices, ownership and availability. Check the snapshot date and field coverage. |
| **Club data** | [Club field guide](reports/team_statistics_content.md) · `clubs` | JSON and CSV for all, home and away splits. Use complete observed fields; keep research projections separate. |
| **VORTEX FDR and fixture forecasts** | [FDR model notes](fpl_vortex_core/docs/fdr_shadow_status.md) · `fixtures_research` | VORTEX fixture difficulty is separate from official FPL ratings and bookmaker odds. This catalog export is for private review, not a replacement for your approved forecasts. |
| **Workbook views** | [Workbook field guide](reports/analytics_workbook_parity.md) · `workbook_review` | Private review only. Some views are blocked; never substitute a guess. |
| **4K design, fonts and colors** | [Premium 4K v2](design_system/premium_4k/README.md) · [rendering instructions](design_system/premium_4k/USAGE.md) | Pin the whole graphics folder for native 3840 × 2160 landscape slides. Existing 8K and portrait profiles are separate. |
| **Existing workbook and graphics** | [Workbook](output/FPL-Vortex.xlsx) · [Graphics and captions](output/Graphics/) | Generated output from the original workflow. Check freshness before reusing it; these are not the shared data interface. |

See the [data index](docs/DATA_INDEX.md) and [data dictionary](DATA_DICTIONARY.md) for the full map and field names.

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

The master engine source, historical evidence, and dated V3 planning archives are consolidated in this tree. The existing export branch remains temporarily available for compatibility with pinned downstream readers. The research forecasts remain labeled research; this source consolidation does not activate a new production model.

- [Shared mathematics contract](fpl_vortex_core/docs/shared_math_contract.md) and [engine layout](fpl_vortex_core/docs/master_layout.md)
- [Model registry](configs/model_registry.yaml), [season scoring rules](configs/season_rules.yaml), and [narration settings](configs/voice_narration.yaml)
- [Model tests, validation and release status](fpl_vortex_core/docs/phase1_status.md) and [research reports](reports/README.md)
- [Independent historical archive](independent_data/README.md)

## Maintain the original workflow

For maintainers only: [original analytics operations, authorization, and delivery verification](docs/original-analytics-operations.md). Consumers do not need these credentials or jobs. This guide changes no workflow or schedule.

## Consolidation

See [consolidation status](docs/ONE_FPL_DATA_CONSOLIDATION.md) for the retained model baseline, historical V3 archives, and remaining live calculation requirements.
