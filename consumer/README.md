# Consume MY-FPL-DATA from another repository

Start with [consumer.json](consumer.json) on **main**. It is the machine-readable entry point: it tells each content repo exactly where to read the shared 4K profile and each dataset. This does not connect, deploy or publish any downstream content.

## Graphics: one source of truth

- Use [Premium 4K v2](../design_system/premium_4k/README.md) for new native landscape FPL VORTEX slides. Render at **3840 × 2160**, sRGB, not an upscale of a sample. Thumbnails use their distinct 1280 × 720 contract. Existing portrait and 8K deliverables are not silently converted.
- Pin a reviewed `main` commit for the **entire** `design_system/premium_4k/` directory, not just the CSS. This gives you matching fonts, tokens, colours, guide, renderer and preflight. Record the commit in each render receipt. Don’t fork token copies or follow a moving design ref mid-render.
- An Actions job can use a read-authorized checkout of this private repo, pinned to that SHA, with its own checkout path, sparse patterns `consumer` and `design_system/premium_4k`, and `persist-credentials: false`. Keep your consumer project checkout separate. Follow the [renderer instructions](../design_system/premium_4k/USAGE.md) to build locally, with real approved assets and checked data.

## Data: one frozen snapshot per content run

| Product ID | Use |
| --- | --- |
| `players` | Official settled player statistics and current official fields. |
| `clubs` | Club JSON and matching CSV, all/home/away. Only numeric values marked complete; keep research fixtures separate and respect historical xG coverage. |
| `fixtures_research` | Private visual/editorial review only. Website/FDR forecast, **not** selected V3 or bookmaker odds. |
| `workbook_review` | Private workbook review, with explicit blocked views. Not cleared for publishing. |

The catalog points to the current validated export branch. Resolve it once each run and fetch all requested products and receipts from that exact commit. The reader checks the Git blob, expected schema and season, freshness (30 hours max), forecast target and deadline, and source receipt digests where provided. It fetches all products before creating a new snapshot directory and writes `snapshot-lock.json` for reproducibility. It never fetches secrets, commits upstream, or publishes.

Use an approved GitHub App installation token or fine-grained PAT limited to **MY-FPL-DATA → Contents: Read**. Store it in the consumer repo's secure secret store as `FPL_DATA_READ_TOKEN` and pass it only as an environment variable. One repo's default Actions token is not authorized to read a different private repo. The reader does not create or broaden any access.

Example, from the consumer repo after placing the pinned source checkout in `shared-vortex` (replace season and GW with the job’s validated target):

```sh
python shared-vortex/consumer/pull.py \
  --product players --product clubs \
  --season 2026-27 --gameweek 15 \
  --output .vortex-input/run-001
```

Explicit review only: add `--allow-research --product fixtures_research` or `--product workbook_review` with an expected `--gameweek`. Never publish those fields as selected V3 or market data. Official field access is not authorization to activate a workflow. If a required source is blocked, stale, null, partial, or from a different GW, stop or omit that field as appropriate. Never fill it from a screenshot, old output, or a competing model. Lock the one selected snapshot and graphics commit for the whole series.
