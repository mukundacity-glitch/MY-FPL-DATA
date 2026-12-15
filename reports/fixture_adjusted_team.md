# Fixture-adjusted club analytics — Tasks 14–19

**14. Opponent strength.** Adapt Day 3's four venue-specific attack and defence multipliers using 20 fixed-point iterations, four equivalent prior matches, geometric recentering, and the original floors and caps. Unlike the original Day 3 previous-season, red-card-weighted forecast prior, this descriptive variant uses equally weighted current-season matches so raw and adjusted per-match statistics describe the same sample. The original prediction model is unchanged.

**15. Venue normalization.** Divide each side's observed NPxG by its opponent's appropriate venue defence strength, then multiply by the neutral arithmetic mean of league home/away NPxG divided by the relevant venue mean. For xGC, divide by the opponent's appropriate venue attack strength, using the opposite venue mean.

**16. Penalty reconciliation.** Use the provider's total and non-penalty fields for each officially matched completed fixture. Penalty xG is total xG minus NPxG. Keep the observed penalty component unadjusted and add it once. Do not assume penalty counts, penalty value, or replace missing split data with zero. Incomplete split coverage makes league-wide rankings unavailable.

**17–18. Attack and defence.** Arithmetic mean across eligible played matches of adjusted NPxG plus observed penalty xG. Higher attacking xG is better, lower defensive xGC is better. Descriptive in-sample estimates, not forecasts. Exact unrounded outputs retain per-fixture components, coverage and source hashes.

**19. Backtest.** Current-season chronological reconstruction with minimum four earlier matches per club; only previous gameweek fixtures whose kickoff plus three hours is strictly before the target deadline may train the estimates. Same shrinkage/venue/penalty inputs for both adjusted and no-opponent-iteration baselines. Compare MAE/RMSE/bias against observed xG and goals over the identical targets. The present-day archive lacks original historical availability timestamps; this is not a strict point-in-time replay. No predictive superiority claim or promotion.

`exports/fixture_adjusted_team/latest.json` is separate from selected forecast and market products. The new analytics does not modify social graphics or any other repository.
