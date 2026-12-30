# Consume MY-FPL-DATA from another repository

Start with [consumer.json](consumer.json) on **main**. It is the machine-readable entry point: it tells each content repo exactly where to read the shared 4K profile and each dataset. This does not connect, deploy or publish any downstream content.

## Mandatory single-engine migration policy

Read [Vortex FPL Data policy](../docs/FPL_DATA_POLICY.md), [archive restrictions](../ARCHIVE.md) and [engine-policy.json](engine-policy.json) before connecting a workflow. The internal V6 candidate is not production-approved; the current catalog below remains unchanged until each consumer passes release gates. After verified cutover, read only the approved canonical edition; never import V1–V5, vendor duplicate math, select an alternative forecast, or silently fall back. Wire provenance/engine/ref/season/GW/freshness/hash checks and diagnostic output into the actual consumer and CI. Continue unaffected validated sections; mark missing/invalid values unavailable, suppress misleading output, and write an explicit DATA NOTE plus authorized operator diagnostic. No new public error posts or schedule changes are authorized here. The JSON policy is a machine-readable target, not an installed runtime enforcement mechanism.

## Table of contents

- [Graphics](#graphics-one-source-of-truth)
- [Data products](#data-one-frozen-snapshot-per-content-run)
- [Access and pull](#pull-a-snapshot)
- [External-source review](#external-source-decision-2026-12-09)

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

## Pull a snapshot

Use an approved GitHub App installation token or fine-grained PAT limited to **MY-FPL-DATA → Contents: Read**. Store it in the consumer repo's secure secret store as `FPL_DATA_READ_TOKEN` and pass it only as an environment variable. One repo's default Actions token is not authorized to read a different private repo. The reader does not create or broaden any access.

Example, from the consumer repo after placing the pinned source checkout in `shared-vortex` (replace season and GW with the job’s validated target):

```sh
python shared-vortex/consumer/pull.py \
  --product players --product clubs \
  --season 2026-27 --gameweek 15 \
  --output .vortex-input/run-001
```

After the pull succeeds, use the files in the new output directory. Keep `snapshot-lock.json` with the content run. If access fails, verify repository authorization and token scope first. If validation fails, check the requested season, gameweek and snapshot age; do not bypass the checks. Do not commit the token or private snapshot files to a public repository.

Explicit review only: add `--allow-research --product fixtures_research` or `--product workbook_review` with an expected `--gameweek`. Never publish those fields as selected V3 or market data. Official field access is not authorization to activate a workflow. If a required source is blocked, stale, null, partial, or from a different GW, stop or omit that field as appropriate. Never fill it from a screenshot, old output, or a competing model. Lock the one selected snapshot and graphics commit for the whole series.

## External-source decision (2026-12-09)

- [FPL Copilot API and availability](https://github.com/amit3992/fpl-copilot/blob/9cd606ce17c5436385f97309a71a5ed666c6e4b3/core/fpl.py) reads the same official FPL feeds for players, results and fixtures. Its squad and transfer actions are account features, not a new dataset. For content, use `players` with `availability_status` and `chance_of_playing_next_round_pct`; a null chance is not 0% or 100%. If exact official injury wording is needed, check the official `bootstrap-static/` record by player ID; the stats product is not a news feed. The FPL availability percentage is also not a Vortex start probability.
- [FPL Copilot scoring](https://github.com/amit3992/fpl-copilot/blob/9cd606ce17c5436385f97309a71a5ed666c6e4b3/core/scoring.py) ranks players with a weighted mix of form, points per game and fixture ratings. It averages the next three fixtures rather than three distinct gameweeks, defaults missing fixtures to neutral, and scales this composite as if it were projected points for transfer hits. Do not import it as xPts, FDR or transfer math.
- [Falcore](https://github.com/ngmoco/falcore/blob/0b26499d6ab1fab10dfb0dfc15cc382736bcc9e6/README.md) is a Go HTTP server framework. It provides no football data or forecast model.

No code, data, dependencies or credentials were imported from either repository. Use official `players` and verified `clubs` fields with Premium 4K v2 for content now. Keep your existing approved projections if you need model figures. The [GW15 readiness check](https://github.com/mukundacity-glitch/MY-FPL-DATA/blob/f8a1fe8d0ad0efcecf32790d2bac625aafb54187/historical_evidence/phase1_validation/phase1_fresh_readiness_dec09.json) records that official player fields changed after the frozen V3 run; fresh selected V3 and its complete decision exports are not approved replacements. Neither external repository closes that gap.

## Current mathematical forecast edition (private)

The consolidated live mathematical engine runs on main every six hours (minute 17 UTC), on relevant source changes and on manual dispatch. It produces one immutable `vortex-forecast-edition` Actions artifact containing `current-predictions.json` and `receipt.json`. Use only a successful main-branch run of `live-math-forecast.yml`, pin its run ID and attempt, and verify receipt provenance against that run. The edition includes player fixture/week/horizon tables, team fixture probabilities and FDR, roster, generic Free Hit and 10-GW Wildcard decisions, chip timing, projected effective ownership and rank-aware captaincy. Personalized transfers require manager state. It is separate from official observations and research exports, which remain unchanged.

Validate downloaded bytes with `python consumer/verify_forecast.py DIRECTORY --season YYYY-YY --gameweek N --deadline ISO_TIMESTAMP` using an independently verified official deadline. Fresh editions are at most 12 hours old. By default, readers retain the last verified edition when it is older than 8 or 12 hours, and after the recorded deadline if a newer gameweek edition has not been published yet. The receipt records a `STALE_EDITION` diagnostic. Pass `--require-fresh` only when a caller explicitly needs a current edition. Reject incomplete, mixed, checksum-invalid, or corrupted editions. Never substitute archived/research forecasts or regenerate mathematical fields in a reader. This is a private validated draft interface, not model promotion or downstream activation. Existing observations keep their current reference until a separate verified migration.

### Stable metric names

Each edition includes `metrics/` with xpts, xmins, xg, xa, xgi, starting_probability, appearance and 60-minute probabilities, 4-bin minutes probabilities, congestion factor, rest days, outcome standard deviation, p10/p50/p90, haul probabilities, defcon (expected FPL defensive-contribution points per fixture), fdr, clean_sheets, team_goals, match_probabilities and player_horizon as JSON/CSV/Parquet. Decision JSON: wildcard, free_hit, lineups, lineup_picks, chip_timing, projected_effective_ownership, rank_aware_captaincy, personal_transfers. These are views of the same forecast, not separate models. The manifest binds every file to its source edition. Observed field EO remains unavailable without a verified sample; personalized transfers still need manager state. No values are fabricated.

### One current forecast command

With the read-only token in `FPL_DATA_READ_TOKEN`, new or migrated live forecast consumers must run `python consumer/current.py --require-fresh --output ./current-fpl-data` (Python callers: `fetch_current(..., require_fresh=True)`). This fails without producing an output directory when the edition is stale, past its deadline, or mismatched to the official upcoming gameweek. Retention remains available only for existing compatibility workflows and clearly labeled historical display; never use a retained edition as a live recommendation. This reader does not approve a new model or production release. The reader selects the latest successful main forecast run, checks the official upcoming deadline, verifies the run receipt and all named metric hashes, and refuses stale, corrupted, mixed or unsafe artifacts. It never downloads an old mathematical branch as a fallback. Additional views expose DEFCON expected contributions/probability, availability, appearance and 60-minute probabilities, player clean-sheet probability, bonus points, overall ownership, captaincy by xPts, and under-10% overall ownership differentials ranked by xPts. Rankings use expected minutes and player ID as deterministic tie-breakers; blank or pending rows remain unranked. Horizon totals explicitly distinguish pending coverage and season-end truncation. EO is not overall ownership.

### Provisional planning inputs

Run `python consumer/estimate_inputs.py exports/topic3_current --season 2026-27 --gameweek 16`
for the GW16 example while that edition is current. Supply the official next week and season
at runtime. The reader enforces the existing 12-hour limit, deadline, receipt, table and
fixture checks. Event source keys must cover weeks 1 through the preceding week.
This checks declared provenance only. It cannot audit the model's training inputs.

Player xpts and expected_minutes are separate. xpts_per_minute divides the two only
when minutes are positive. Blank and pending rows keep coverage and null metrics.
Fixture model_lambda_home/away give team goals, home_clean_sheet_probability and
away_clean_sheet_probability use a 0–1 scale. Join by team and fixture IDs.
Consumers own their forecasts, rankings and squads. The full edition validator
still requires decisions. The legacy producer still generates them.
No settled target outcomes or model comparison are required for this read.
