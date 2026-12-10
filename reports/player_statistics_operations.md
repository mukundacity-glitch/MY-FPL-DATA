# Official player-statistics refresh

See the [field-by-field audit](player_table_field_audit.md) for the seven screenshot references and the source decisions.

Run from the repository root with Python 3.11+; the refresh uses only the standard library:

```bash
export PYTHONPATH=fpl_vortex_core/src
python -m fpl_vortex_core.publishing.player_statistics --output /tmp/vortex-player-statistics
python -m fpl_vortex_core.publishing.player_statistics --output /tmp/vortex-player-statistics --verify-only
```

Each successful refresh creates a content-addressed JSON and CSV pair. A small atomic pointer changes only after both files are generated and read back. The current validated snapshot is staged privately as `exports/player_statistics/latest.json.gz` with its QA receipt; the CSV is derived losslessly from canonical JSON (except spreadsheet-formula protection applied to text labels). Use the verified bundle for tables/charts and filter/rank on the numeric fields, without replacing nulls by zeros.

- Player roster, prices, ownership, status, and fixture list are current official observations. Match totals, apps, rates and form are based only on officially settled gameweeks, independently corroborated by fixture outcomes and detailed score explanations. A partial gameweek does not pollute the settled stats; market data can still update. No captures are presented as predeadline model history.
- Use sum of event values; appearances are per-fixture. Weighted form uses 0.85 decay per observed settled GW and 3/5 settled-GW rolling windows. Zero-minute rates and zero-variance z-scores are null. Position z-scores use only players with at least 180 settled minutes.
- Bootstrap and fixtures must be coherent and no more than 30 minutes old. Settled event detail may be cached for up to 24 hours, but must postdate the final kickoff by at least 90 minutes, match the fresh season's fixture IDs and reconcile with the current season totals when no match is unsettled. SHA-256 receipts capture source bytes and clocks. Schema/type/range failures or conflicts abort rather than write a valid-looking snapshot. Read-back verifies byte hashes and the CSV projection.
- Unavailable provider columns are explicitly documented per field and carry explicit null values in the export. No undocumented scraper, no paid source, no synthetic shots or proxy xGOT. No changes to prediction-model selection or incumbent formulas, and no publication to downstream platforms.
- Automation is isolated from existing production workflows. GitHub scheduled events require a workflow on the default branch, so do not treat a workflow on the Phase 1 branch as a live GitHub cron. The private refresh uses a separate scheduled task restricted to this one branch; the prior forecast/research tasks remain paused. Verify the latest receipt time before downstream use.

Verified Dec 9, 2026: 679 current players, 9,267 historical player/GW records across 14 settled gameweeks, 18,333 exact official season/event comparisons, and 4,074 independent checks of appearances, minutes, points and rates. The final replay also reconciles eight score-category totals per player/GW (74,136 checks). Example figures match the screenshot at its displayed precision: Cherki 8.47 points/90 over 595 minutes; Gabriel five DEFCON hits; Verbruggen 16.7 points per £m and no applicable DEFCON hit rate.

The scheduled entry point is `bash automation/refresh_player_statistics.sh <output-directory>`. It prepares and checks the export before the two-file branch update; the scheduled runner must never commit one file without the other.
