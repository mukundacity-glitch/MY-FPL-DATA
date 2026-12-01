# MY-FPL-DATA — FPL Vortex analytics

This private repository is the authoritative home for the existing FPL Vortex Excel V8 project. No separate repository is required.

## Initial installation

The original V8 archive contains the dashboard, 13 worksheet layouts, actual branding assets, archived model inputs, PNG renderer, X caption generator, Drive and Sheets publishers, and tests. Upload **FPL-VORTEX-EXCEL-v8.zip** at the repository root, unmodified. The bootstrap refresh workflow installs the package (excluding its duplicate workflow and README), runs its tests, and then attempts the live refresh. It never replaces a deployed source file with the archive automatically.

The scheduled job checks at :07 and :37 UTC each hour (GitHub Actions scheduling is best effort). Outputs are saved to fixed paths in `output/`, including `FPL-Vortex.xlsx`, analytics JSON, and the Graphics subfolder. Archived graphics are not current forecasts; unavailable and stale reports must not be posted. Price Watch and Day 3 fixture artwork may be withheld if required source imagery is unavailable.

## Google Drive (optional)

The destination folders already exist. The workflow uses:
- My EXCEL sheet: `1Xu19DnKVz-Zhb2q90lQXl5MfIPKUH0pd`
- Graphics: `1oo-NsVznE3FXFTc7COmzFnoUKTcCEnVw`

To enable Drive mirroring, configure the repository Actions secret `GOOGLE_DRIVE_OAUTH_JSON` with a Google authorized-user OAuth credential including a refresh token, Drive API enabled, and the Drive scope. Do not commit credentials. The ChatGPT connector cannot transfer its authorization to GitHub Actions.

Optional Sheets viewing copy: set `GOOGLE_SHEET_ID` to the dedicated native spreadsheet ID and supply `GOOGLE_SHEETS_OAUTH_JSON` with the Sheets scope.

The source package's original README is installed as `docs/V8-original.md` for details. Its earlier repository-name instructions are superseded by this repository. No X auto-posting is enabled by this analytics project; text files are intended for copy/paste.

## Status

The V8 package passed 20 local tests. Live data, workflow execution, and Drive authentication have not yet been verified. Do not treat a successful GitHub source upload as a successful live data refresh.

## Strict live delivery

Full delivery is mandatory. Set MODEL_RELATIVE_PATH to the real producer's current output directory (manifest.json and player_gameweek_forecast.json); set MODEL_REPOSITORY and MODEL_READ_TOKEN if in another private repository. The producer must actually regenerate forecasts within 45 minutes; the archived data/seed directory is not valid. The original model is not replaced with fabricated analytics. Configure GOOGLE_SHEETS_OAUTH_JSON and GOOGLE_DRIVE_OAUTH_JSON as authorized-user credentials; the existing spreadsheet ID and folder IDs are defaults. Never put credentials in the repo. A successful run requires fresh data, all 14 workbook tabs, 13 PNGs and 39 text files, exact Sheets readback and verified Drive checksums/timestamps. Model Confidence is a workbook tab; confidence is also included in existing player graphics to preserve the required count of 13. Existing outputs remain untouched when local validation fails.
