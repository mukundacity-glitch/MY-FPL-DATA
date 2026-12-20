# VORTEX mathematics 6.0.0 • isolated candidate

Follow the [active V6 checklist](ACTIVE_CHECKLIST.md) for current evidence, remaining verification and release gates.

The wheel contains only `vortex_math` and its private math modules. The public entry point is `from vortex_math import metrics`. There is one player formula, no model selector and no runtime dependency on notebooks, consumer code or old packages. The GW16 sample is provisional. No production workflow has switched to this branch.

## Inventory and conflicts

[Source inventory](inventory.json.gz) indexes nine checkouts of eight repositories at the commits in [validation metadata](shadow_validation.json). It includes 2,453 source units including extracted notebooks and archive members, file SHA-256s, tags and 11,432 candidate Python functions. [Duplicate index](duplicates.json.gz) maps normalized fingerprints to repo, path, line and name. There are 1,222 repeated groups over the size threshold, including 986 across checkouts. Helpers and tests are included. These are leads for review, not 1,222 mathematical errors. Two notebook installation cells did not parse as Python. Static inspection cannot prove runtime paths or equivalence of differently written expressions.

| Area | Conflict or dependency | Migration check |
|---|---|---|
| MY-FPL-DATA | Parallel selected player, portable player and original notebook paths. DEFCON handling differs. | Pin one edition. Retire old entry points only after caller verification. |
| fpl-site and site-app | Repeated fixture_projection and xmins_estimate. Site can use the portable path without summaries. | Compare every player ID, fixture and horizon. Prevent silent no-history fallback. |
| FPL-VORTEX-YOUTUBE-POST, Day 1–3 | Day 1/2 can read hub data. Day 3 retains local fallback. Across checkouts forecast_from_history and _dc each have seven copies. | Keep content, graphics and timing local. Replace math imports and test saved outputs in order. |
| Telegram-Bot, WC/FH | Local forecast groups, embedded optimizer and fallback calculations overlap website and video code. | Move metric reads only. Leave lineup, budget, captain and chip choices local. |
| FPL FDR and FPL-VORTEX-AGENT | Existing FDR comparison and models/day3_fixture_forecast.py can differ from hub odds. | Compare fixture IDs, venue, lambdas, CS, continuous FDR and display bands. |
| Vortex-Injury-Price-Discord | src/comparison_board.py aggregates fixture points. Missing rows can change totals. | Verify nulls, doubles and combined totals. Keep rendering local. |
| Vortexnews-bot-Xpost | src/fpl_feed.py uses local statistics. team_form occurs in four copies across checkouts. | Compare published fields offline. Do not exercise posting. |
| FPL-SHORTS-1 | tiktok/day1_video3/copied_math.py and vendored Telegram logic can drift. | Replace copies after dry-run comparisons. Preserve media assets. |

## Selection through GW15

[Rolling results](rolling.json) use 9,267 player-weeks across GW2–15 with GW1 as initialization. Lower errors are better. Each fold uses earlier observations, the previous season team prior, a cutoff two hours before the first kickoff, and no future outcomes. Input membership requires prior observations. This is a retrospective component test. Player identities, team assignments and positions use the GW15 roster. Provider history may include retrospective corrections. Historical injury snapshots, prices, set-piece orders and official ep_next are unavailable for all origins, so the experiment suppresses those signals. V4.6 uses its own team rates with neutral strength. The selected recent-history approach uses the hub team context. No GW16 result entered selection.

| Method | Points MAE | Minutes MAE | Points RMSE | Minutes RMSE |
|---|---:|---:|---:|---:|
| V3 reconstruction | 1.247 | 14.88 | 2.165 | 26.65 |
| V4.6 base | 1.269 | 19.17 | 2.152 | 25.14 |
| V6 selected, V5 recent-history arithmetic | 1.151 | 12.78 | 2.150 | 24.41 |
| Same with direct DEFCON and card adjustments | 1.164 | 12.78 | 2.173 | 24.41 |

The selected formula won points MAE in all 14 folds against both earlier versions. V4.6 had lower points MAE among 3,580 player-weeks with at least 180 prior minutes (2.130 vs 2.204). The small overall RMSE difference is inconclusive. These data informed selection and are not independent holdout evidence. Direct adjustment increased MAE in 13 folds. Both estimates are surfaced separately. Actual fixture scores still include awarded contributions and discipline. Team component goals and Poisson odds/FDR retain the validated incumbent. Independent superiority of every auxiliary metric has not been established.

[Origin evidence](evidence.json) includes the pinned ten-season team benchmark, the 150-match GW1–15 neutral-strength team replay and GW15 snapshots covering 679 common players. Git commit times proxy for website capture. V3 origin differs. The later snapshot matches V3 starts, minutes, availability status and chance. V5 default minutes MAE was 28.21 there, compared with 11.33 when recent histories were supplied. This sensitivity experiment uses the website's own priors and differs from the controlled rolling design. The separately preserved V4.6 file has SHA-256 c209a76c86254c176f8bcbae1bce78c15fcc239adbbfd258ccc705771371505f. All nine code cells parsed. Only four numeric helpers, the data class and four base engine methods were loaded. V4.1 and V4.6 strategy overlays have not been certified.

## Contract and evidence

[Validation](validation.json) covers 230 team fixtures, 15,709 player fixtures and [683 provisional players](gw16-provisional.json.gz). The pinned source is the independent archive plus the team table of the existing hub export. The reader recomputes team goals, probabilities and FDR, and ignores incumbent player predictions. The team input digest covers decoded JSON. The archive digest covers gzip bytes. Reject expired inputs and mismatched digests. Use immutable source references from one reviewed edition. The sample clock below is strictly for offline reproduction.

```python
from datetime import datetime
from vortex_math import metrics

bank = metrics.open_bank(
    "independent_data/archive/latest.json.gz",
    "exports/metrics_current/current-predictions.json.gz",
    archive_sha256="7d3a8082a5c36184d95fef8acd18a7da857ffd0e819565fa1fd615408f34a129",
    forecast_sha256="986586e3bdc2e53d83fa9451ef5e78fac065ee816f487d48d5431bbb762d2ada",
    season="2026-27", gameweek=16,
    now=datetime.fromisoformat("2026-12-18T15:55:00Z"),
)
player = bank.player(1, 16)
fixtures = bank.team(1, 16)
six_weeks = bank.horizon(1, 6)
```

xpts_per_minute is xPts divided by xMins. Zero minutes yields null. Probabilities range from 0 to 1. Team values are per fixture. Blanks score zero, doubles sum both fixtures, unresolved data remains pending. The minutes calculation uses the last six settled events including DNPs. Long horizons reuse current availability and observed rates, so they are provisional. Historical DGW event totals are not separate match histories. Verify that distinction and the expanded BPS, return distribution, role and news fields before migrating consumers that rely on them.

## Reproduction and rollback

Use a full checkout with the pinned Git objects and Python 3.11+ on Linux. Supply fpl-site including the two revisions in replay.py and olbauday/FPL-Core-Insights at 4208ff65d04d9d1b7042aa8242c5a9a52092285b. V4_FILE is a private local copy. Keep it out of Git.

```sh
python -m pip install --no-deps .
python research/v6/rollback.py
python research/v6/replay.py "$V4_FILE" "$SITE_REPO"
python research/v6/parity.py "$PROVIDER"
OPENBLAS_NUM_THREADS=1 python research/v6/rolling.py "$V4_FILE" "$PROVIDER"
python research/v6/validate_shadow.py
python research/v6/validate.py
```

[Shadow parity](parity.json) compares the V3 calculation path against the reference code and archived GW15 output after rebuilding from 140 prior games. This proves baseline reproduction. V6 intentionally differs from that baseline. The 5 V6 tests and 6 shadow tests are separate. The wheel excludes research and all legacy trees.

The [rollback branch](https://github.com/mukundacity-glitch/MY-FPL-DATA/tree/archive/pre-v6-20261218) points to 1f1b4d1d93526e71b0f4cff01a5e242b2757afc5. Verify its 692 tracked files using [rollback.sha256](rollback.sha256) or rollback.py. Restore in a separate worktree with `git worktree add --detach ../pre-v6 1f1b4d1d93526e71b0f4cff01a5e242b2757afc5`. No production rollback is needed. Retain existing consumers until each passes shadow verification and the owner approves its migration.
