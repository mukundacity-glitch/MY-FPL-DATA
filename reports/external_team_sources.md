# Supplementary match results and xG research sources

Current production sources, official FPL fixture identity and VORTEX formulas
are unchanged. Run from MY-FPL-DATA:

```sh
PYTHONPATH=fpl_vortex_core/src python -m fpl_vortex_core.ingestion.external_team_research \
  refresh --season 2026-27 --output exports/external-team-research
```

- **Football-Data:** the [2025/26 E0 CSV](https://football-data.co.uk/mmz4281/2526/E0.csv)
  loaded 380 settled Premier League matches with 20 clubs. The normalized
  ledger keeps results, optional shots/on-target counts, corners, cards, and separate
  average pre-closing and closing odds for historical research only. The source
  does not verify when those odds were available. The form helper excludes the
  cutoff date and future results.
- **Understat:** tries the public EPL fixture feed for the specified season,
  imports observed match xG only for completed fixtures and keeps xG, xA, npxG and
  minutes in a separate player-season table. Per-90 stats stay null at zero
  minutes. It never asserts an unverified timezone. The
  `understat-shots-import` command validates an existing match JSON for a
  single explicit match; it preserves position, body part and situation,
  and does not bulk-query a paid or unverified service. The Dec 9 public site returned a maintenance HTML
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

The automated daily free refresh keeps this separation and never calls the
Actor. Official FPL remains the source for upcoming fixtures, deadlines and
FPL IDs. An observed xG/odds feed is not a new or authorized model; build and
evaluate a challenger in chronological held-out folds before any promotion.

### Optional providers, off by default

- [PitchAPI shot reference](https://pitchapi.dev/docs/shots): a separate
  provider with metres-based coordinates and its own match/player IDs.
  Its [free plan](https://pitchapi.dev/pricing) requires a key to collect data.
  A saved match or single-shot response can be validated locally using
  `pitchapi-import --payload … --source-url … --season … --observed-at … --output …`.
  Use the original API URL without a token. No name-only join to FPL IDs.
- [BigBallsData soccer coverage](https://bigballsdata.com/soccer-api) and
  [OpenAPI reference](https://bigballsdata.com/openapi.json): the basic
  match statistics payload can provide documented count fields. Per-match
  expected goals and xG leaderboards require a paid tier and are excluded
  from the free adapter. A saved authorized match-stat response can be
  imported with `bigballs-import --payload … --match-id … --season … --observed-at … --output … --rights-verified`.
  A declared season is not a verified FPL fixture join.

No keyed provider is required for the daily task. It will not create accounts,
start trials, consume paid credits or allow a provider result into production.


When direct Understat is unavailable, a previously authorized EPL season JSON
can be imported locally with `understat-league-import --payload … --season …
--observed-at … --output …`. The observation time must come from the actual
capture, not the import time. PitchAPI, BigBallsData and manually imported
Understat payloads are never substitutes for a missing free refresh.
