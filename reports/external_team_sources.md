# Supplementary match results and xG research sources

Current production sources, official FPL fixture identity and VORTEX formulas
are unchanged. Run from MY-FPL-DATA:

```sh
PYTHONPATH=fpl_vortex_core/src python -m fpl_vortex_core.ingestion.external_team_research \
  refresh --season 2026-27 --output exports/external-team-research
```

- **Football-Data:** the [2025/26 E0 CSV](https://football-data.co.uk/mmz4281/2526/E0.csv)
  loaded 380 settled Premier League matches with 20 clubs. The normalized
  ledger keeps results only. Odds in the CSV are not imported as predictions.
- **Understat:** tries the public EPL fixture feed for the specified season,
  imports observed match xG only for completed fixtures, and never asserts
  an unverified timezone. The Dec 9 public site returned a maintenance HTML
  page instead of fixture JSON. Refresh returned exit 2 and saved the good
  Football-Data result; it did not use stale xG, trigger a paid fallback, or
  mark the xG feed verified. See [the actual run receipt](../historical_evidence/phase1_validation/external_team_refresh_dec09.json).
- **Apify:** the [Serenido Actor](https://apify.com/serenido/football-xg-scraper)
  charges per result. Its `table` mode supplies team expected league points,
  not player FPL xPts or xG90/xA90. Live execution is manual-only with an
  explicit cost cap and `APIFY_TOKEN` in a secure environment variable.
  An existing dataset can be verified locally using `apify-import`
  without using credits. Both paths were tested offline; no Actor was started.

To import a previously retrieved team table, keep its original observation
timestamp and provide its JSON file:

```sh
PYTHONPATH=fpl_vortex_core/src python -m fpl_vortex_core.ingestion.external_team_research \
  apify-import --season 2026-27 --payload /path/to/table.json \
  --observed-at YYYY-MM-DDTHH:MM:SSZ --output exports/external-team-research
```

Commit receipts/digests, not provider raw data or tokens. Review each provider's
terms and data rights before redistributing payloads. Match xG is a post-match
observation: use it only for later fixtures when its original availability
can be proven. Do not use cumulative current standings to recreate earlier
predictions or silently substitute for a different metric.
