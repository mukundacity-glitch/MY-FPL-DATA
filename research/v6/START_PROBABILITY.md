# Vortex FPL Data start probability candidate

Use `metrics.candidate_start_probability(history, target_gameweek=gw, prior_probability=rate)`
from the V6 research package. The target is a starting XI selection for one
fixture. A substitute appearance is a non-start. Unknown observations are
omitted. The input requires settled starts attributable to single fixtures.
Apply neither the estimate nor the validation result to unallocated double
gameweeks. The API does not derive start chances from expected minutes.

The candidate shrinks exponentially weighted starts toward an earlier cohort's
start rate. Selection used GW4–9 and chose a 0.5 observation prior with a
1.5-gameweek half-life. The review used GW10–15 and previously appeared players
who could be matched to official outcome rows. At each origin the input admits
only earlier rounds whose latest kickoff plus six hours preceded the target
deadline. Historical source capture timestamps were unavailable. This is a
retrospective review using published settled data and a conservative time
filter. Archive records can have retrospective corrections.

| Model | Player-weeks | Brier score | Log loss | Calibration error (10 bins) |
| --- | ---: | ---: | ---: | ---: |
| Pooled rate | 2,766 | 0.24949 | 0.69212 | 0.00797 |
| Previous shrunk recent | 2,766 | 0.16741 | 0.51850 | 0.13322 |
| Selected candidate | 2,766 | 0.13850 | 0.43718 | 0.02546 |

Lower is better for all three scores. The selected candidate's Brier score was
17.27% below the previous baseline on this cohort. The pooled rate has low
aggregate calibration error and little ability to distinguish players. The
six-gameweek block bootstrap is illustrative.

Release status remains research-only. Forward pre-deadline receipts, actual
lineup and availability input contracts, cold-start and double-gameweek tests,
and consistency checks with appearance probability and xMins are still needed.
The new API is opt-in. It leaves existing bank output fields and usage unchanged.

Reproduce with the gzip archive at MY-FPL-DATA commit
`f4e207503a21b678f071f8645cbed1ae1da7d382`,
`independent_data/archive/latest.json.gz`. Git blob
`28eb9660c66ee331bb9a61ce7f33052fde18dcf8`.

```sh
PYTHONPATH=. python research/v6/start_probability_validation.py latest.json.gz \
  --sha256 f9965f05c7b9b335c89a074b0a3f46efeb3c9d878d981ce09afe89932c2b40c7
PYTHONPATH=. python -m unittest discover -s research/v6 -p test_start_probability_validation.py
```
