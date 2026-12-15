# Local FPL FDR market comparison

This is the original FPL FDR historical market comparison ported as local Python code. See `market_reference_provenance.json` for exact original source versions. It is not an alternative player or team forecast and does not fetch or execute code from the video repository.

- Original power de-vig, market-only independent Poisson rate fitting, parameter configuration, exact fixture join, pre-deadline receipt validation, and latest-settled-round comparison are unchanged.
- Canonical input: the master team's fixture-level `match_observations`; only provider-confirmed, officially settled observations are admitted.
- Free Football-Data.co.uk documented pre-match closing 1X2 and O/U 2.5 consensus is the first source. If complete closing coverage is unavailable, only a complete local original receipt-backed odds archive can substitute; no mixing. No paid/live odds API is invoked.
- The output `exports/market_comparison/latest.json` includes fixture and team observed xG/xGC, market-implied goal rates and the original attack delta. The defence delta is the negative opponent attack delta; positive is favourable in both metrics. Market rates are recovered from observed xG minus the original attack delta, without rounding.
- Totals cover only the last settled gameweek; do not present these as season-long adjusted metrics or future market odds. Missing comparisons are null with explicit coverage/source status. Blank/double rounds follow original fixture identities.
- The fallback archive is optional, local at `historical_data/market_odds`, and must contain original timestamped receipts and checksum-verified objects. Existing live-odds secrets or quotas are not copied or used.
- Independent from selected forecasts, score projections and all social publishing. Master refresh will run the local comparison as an additional product.
