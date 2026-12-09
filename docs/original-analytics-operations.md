# MY-FPL-DATA — FPL Vortex analytics

## Shared FPL Vortex source for other repos

- [Consumer guide](../consumer/README.md) · [Machine-readable catalog](../consumer/consumer.json) · [Premium native 4K graphics v2](../design_system/premium_4k/README.md)
- For a render, pin a reviewed graphics commit and pull one validated data snapshot. The catalog distinguishes official observations, private research, and unreleased selected V3. No downstream repo or workflow is linked automatically.

This repository runs the original Vortex player prediction model and publishes a complete workbook, 13 social graphics and 39 text files every 30 minutes (:07 and :37 UTC, GitHub Actions best-effort). No X or YouTube posting is performed.

## Exact original model
The original Day 1 source `mukundacity-glitch/FPL-VORTEX-YOUTUBE-POST/1_final_day1.py` is pinned to commit `ecb350834cabb593ef134288659590aec6837160`, blob `c9071482f7e87865dd7b61512b34fcdf3b8f891d`. The isolated runner executes the actual 18 model blocks through Phase 12 (before all video cells), using the original FPL Core repository and local read-only copies of the original Drive inputs and history. It does not modify the source repo or sync model state back to its source Drive folders. The actual immutable Phase 12 snapshot is consumed directly. Archive `data/seed` is never used for scheduled runs. If original evidence/inputs or execution are incomplete, the workflow fails. Original model release flags are retained; if the release gate is closed, shortlist is explicitly research-only, not an approved recommendation.

## Authorization — required
Use the same Google authorized-user OAuth grant already used by Day 1. In MY-FPL-DATA Settings → Secrets and variables → Actions, add either:
- `GOOGLE_DRIVE_OAUTH_JSON`: authorized-user JSON with client_id, client_secret, refresh_token, token_uri (Drive scope); or
- `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, `GOOGLE_OAUTH_REFRESH_TOKEN`: the three existing Day 1 Drive credential values.
Never commit credentials. Google Drive and Google Sheets APIs must be enabled in the same Google Cloud project. A separate `GOOGLE_SHEETS_OAUTH_JSON` is optional if the Drive grant has Sheets access. The connector's own credentials are not transferable. Optional `ODDS_API_KEY` uses the original benchmark source if authorized.

The existing spreadsheet ID and the existing output folder IDs are configured as defaults. Destination is the dedicated FPL Vortex — Player Analytics Google Sheet and My EXCEL sheet/Graphics. Files are overwritten by managed identity and checksum, never duplicate-created or unrelated files overwritten. Separate Model Confidence tab shares social graphic space with Player xPts so there are 14 tabs and 13 PNGs. A run must pass local model/data/row/freshness/count validation, exact Google Sheets readback, Google Drive checksum/ID/modified-time readback, and exact Drive folder file count. Old outputs are not replaced if local validation fails; if a remote write fails after another succeeds, the run is red and retry is required. GitHub publishes verified delivery receipts after both services succeed.

## Verification
Do not treat a green old workflow or an old November 29 snapshot as current. Check two consecutive schedule-triggered runs and compare their published receipts. The first strict run is intentionally red if authorization is absent. Full live model execution and delivery are unverified until authorization and successful runs.

The final delivery receipt is stored at `output/delivery_receipt.json` and in the Actions artifact. It records the run URL, trigger, source timestamps, exact Google Sheet tab row counts, and all 53 Drive IDs and modification times. The second consecutive successful schedule-triggered run proves unchanged file IDs, unchanged spreadsheet ID, and strictly increasing data and Drive timestamps. Synthetic unit-test data stays in temporary test directories; it is never published.
