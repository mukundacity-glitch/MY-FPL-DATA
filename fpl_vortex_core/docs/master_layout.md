# MY-FPL-DATA master layout

The Python project uses the standard `src` package layout. The requested
logical names are importable from `fpl_vortex_core`:

| Package | Responsibility |
| --- | --- |
| `team_math` | Named team inputs and calculations; original FPL-FDR remains the incumbent reference |
| `player_math` | Source-named xPts, usage, minutes and BPS entry points |
| `decision_engine` | Season scoring, transfer costs and paired evaluation |
| `optimization` | Wildcard (1–10 GWs) and Free Hit, with caller-supplied budget |
| `benchmarking` | Walk-forward and acceptance gates |
| `validation` | Freshness, schema checks, verified package reads and readiness checks |

These import the existing implementations. Nothing was copied into a
second execution path. `adapters`, `benchmark`, `contracts`, `ingestion`,
`media`, and `publishing` still own their existing code, and old imports
remain valid. Other projects are read-only references.

- `configs/`: master settings, exact narration profiles, scoring and promotion gates.
- `design_system/`: versioned brand tokens and generated Python/CSS/TypeScript themes.
- `schemas/`: stable validation schemas.
- [`historical_data/`](../../historical_data/): independent archive and historical data index.
- [`forecast_archive/`](../../forecast_archive/): immutable forecast and settlement receipts.
- `legacy_benchmarks/`: original source and research adapters; never implicit fallbacks.
- [`exports/`](../../exports/): private local generated bundles; payloads are ignored by Git.
- `tests/` and `fpl_vortex_core/tests/`: repository and core regression suites.
- [`reports/`](../../reports/): status, migration plan and validation evidence.

## Current-data readiness check

Run from the repository root with the incumbent bundle, its immutable content
identity, and the roster pinned to that bundle:

```bash
PYTHONPATH=fpl_vortex_core/src python -m fpl_vortex_core.validation.phase1_check \
  --bundle PATH_TO_VERIFIED_SHADOW_BUNDLE --sha256 SHADOW_BUNDLE_SHA256 \
  --roster independent_data/archive/latest.json.gz --output exports \
  --budget-tenths 1049
```

The tool checks the selected bundle against the same official data used for
a fresh research comparison and writes a receipt. Exit 2 means the release
gate deliberately stayed shut; research comparison alone cannot promote a
model, claim a fresh V3 forecast, or change a production pointer.
