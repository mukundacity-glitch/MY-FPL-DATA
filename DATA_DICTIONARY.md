# FPL Vortex data dictionary

[Latest downloads](README.md#latest-downloads) · [Season/gameweek index](docs/DATA_INDEX.md) · [Consumer schema catalog](configs/consumer_exports.json)

## Read the status before using the number

- **Observed:** A result, official statistic, or current market observation. Observed xG describes shots already taken, not a forecast for the next match.
- **Research forecast:** A model estimate, not live selected V3 output. A forecast remains tied to its source capture and target deadline.
- **Partial / Not available / Pending fixture:** Preserve coverage and published status. Do not turn missing data into 0 or rank partial observations with complete observations.
- **IDs:** Use team, player and fixture identifiers within the season. A player's FPL ID can change across seasons. Do not join historical transfers by name or current club alone.

## Player fields

Field | Meaning
--- | ---
`price_gbp_m` | Current official FPL price in £ millions
`ownership_pct` | Official ordinary ownership, not effective ownership
`event_price_delta_gbp_m`, `season_price_delta_gbp_m` | Observed price movement in the current event or since the season start
`price_pressure_pct` | Signed provider price-threshold progress, not actual price ROI or a probability
`totals.total_points`, `totals.minutes`, `totals.appearances`, `totals.starts` | Settled player statistics; appearances count actual positive-minute fixtures
`per90` | Settled totals × 90 ÷ minutes; undefined at zero minutes
`minutes_per_appearance` | Settled minutes ÷ appearances
`defcon_hits`, `defcon_hit_pct` | Count of qualifying player-fixtures and rate among appearances; not defensive action counts or total bonus points
`effective_ownership_pct` | Captaincy-weighted exposure where verified; current representative value not available. Historical cohorts are labeled separately.

## Club fields

Field | Meaning
--- | ---
`views.all`, `views.home`, `views.away` | All, home-only or away-only settled league matches
`fpl_points` vs `league_points` | Sum of actual player FPL points by club/fixture vs 3/1/0 points from the club result
`observed_xg`, `observed_xgc`, `observed_xgd` | Observed team xG, opponent xG, and their signed difference
`clean_sheets` | Matches with zero goals conceded; per-match display is a percentage
`defcon_hits_against` | Actual opponent qualifying player-fixtures
`value`, `display`, `covered`, `matches` | Numeric result or null, content-safe label, number with evidence, and total match denominator

## Forecast and view fields

Field | Meaning
--- | ---
`xpts`, `expected_minutes` | Model expected FPL points and minutes for the fixture or gameweek
`projected_goals`, `projected_goals_against` | Team model's mean forecast, not observed xG or bookmaker odds
`cs_probability` | Conditional model clean-sheet probability on a 0–1 scale
`expected_league_points` | 3 × win probability + draw probability; not FPL player points
`attack_fdr`, `defence_fdr`, `overall_fdr` | Ordinal model display bands, lower is easier; official FPL fixture difficulty is a separate field
`xpts_per_gbp_m` | Forecast points divided by current price; use only within a matching forecast scope
`generated_at`, `target_deadline`, `settled_gameweeks` | Export time, deadline boundary, and rounds used for verified actual statistics
`observed_current`, `research_only`, `blocked` | Workbook view status; blocked views must not be posted or used as live forecasts

See [player field audit](reports/player_table_field_audit.md), [team table details](reports/team_statistics_content.md), and the [forecast schema](schemas/master_forecast.schema.json) for the specific contracts.
