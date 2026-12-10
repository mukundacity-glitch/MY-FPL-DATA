# FPL Vortex Player Analytics workbook: refresh coverage

Read-only review of all 13 tabs in [the referenced workbook](https://docs.google.com/spreadsheets/d/1T4hmjeR3w_UXi3al_NgJneGpza6so6K6xtAt48YG7mM/edit). It was last edited December 1, 2026. The six forecast-facing pages show a November 29 GW13 snapshot; the two Top 100 tabs are placeholders. No edits to this workbook and no changes to other repositories.

| Worksheet views | Source and status in MY-FPL-DATA |
| --- | --- |
| Start Here | Dynamic status index covering every section. |
| Player Data | Verified observed player data, market price and ownership. Selected V3 forecast status is explicit. |
| Team Form - Last 5 | Official settled Premier League matches; W/D/L, GF, GA, league points and clean sheets. |
| Price Watch | Official observed current-event and season price changes, transfers in/out/net. No price predictions. |
| Fixture Difficulty | Official next-GW FPL ratings and separately labeled five-GW research attack FDR planning. Pending fixtures are not ranked as complete. |
| Player xPts, Expected Minutes, xPts Value, Insights, Transfer Picks | Labeled current research rankings. Value is xPts/current price. Shortlist is up to three per position with xMins at least 60. These are not selected V3 outputs or individual transfer recommendations. |
| Haul Potential | Blocked until selected V3 provides a verified current distribution. No 10+/15+, P10/P50/P90 or selected V3 confidence estimates are inferred from mean points. |
| Top 100 Template, Top 100 Transfers | Blocked pending a verified official Top 100 manager cohort and matching transfer snapshots. Overall ownership or transfer volume is not elite data. |

Pull `exports/workbook_views/latest.json.gz` from the private Phase 1 branch. It includes the source scopes, season, target gameweek, generation time and named view statuses. Use it as data, not publication approval. The daily V3 context job generates this file from the same verified official input capture as the player and club tables. No Google Sheet is written by that job.
