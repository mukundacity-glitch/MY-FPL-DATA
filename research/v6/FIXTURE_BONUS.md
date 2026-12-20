# Vortex FPL Data fixture BPS and bonus

## Observed allocation

`metrics.allocate_fixture_bonus(bps_by_player)` awards bonus from a
complete fixture BPS table, including signed scores. Equal BPS share the
same competition rank. The next rank skips everyone tied above it.
Ranking uses both clubs together. See the
[Premier League 2026/27 BPS rules](https://www.premierleague.com/en/news/4679946/whats-new-in-202627-fantasy-changes-to-bonus-points-system).

Independent replay matched the official award map for all **150 settled
GW1–15 fixtures** in the pinned edition. It checked 4,544 published BPS
rows, 474 awards and 46 fixtures with ties affecting bonus. This validates
bonus allocation from supplied BPS. Full Opta event-to-BPS reconstruction
is outside this contract.

## Forecast candidate

`metrics.candidate_fixture_bonus(team_players, appearance_weights, bps_history,
fixture_id=..., target_gameweek=...)` accepts one verified two-club cohort
and strict earlier single-fixture BPS observations. Weighted historical
BPS draws are shrunk toward the supplied cohort. It samples appearances
conditioned on at least eleven per club, then allocates the bonus awards
across both clubs for each sampled fixture. Seeded sampling is
deterministic. Conditional BPS draws are independent. Substitution caps,
red-card timing, and shared event dependence are outside this prototype.

GW10–15 used 60 retrospective forecast fixtures. Cohorts were inferred
from earlier BPS records and last observed clubs, and no target roster
or realized appearance information entered predictions. Historical BPS
records are an appearance proxy in this replay. The validation tracks
players with official minutes whose BPS scores are absent. Such omissions
do not become zero BPS. There are 193 official bonus recipients, all in
the reviewed forecast cohorts. These are retrospective results in the
same season, with no contemporaneous archive proving production-time
availability of the earlier sources.

| Metric | Historical rate comparison | Fixture candidate |
| --- | ---: | ---: |
| Any bonus Brier, 2,489 forecast rows | 0.07031 | 0.06874 |
| Any bonus log loss | 0.26303 | 0.25513 |
| Bonus points MAE | 0.25524 | 0.26975 |
| BPS MAE, 2,466 matched rows | 7.55956 | 7.74814 |

The candidate improves binary bonus probability scoring. The baseline
is better for expected bonus points and BPS under MAE. This comparison
uses simple historical-rate baselines and does not replace the current
production bonus component. Prospective settled fixtures, timestamped
roster and appearance inputs, complete participant coverage and event
attribution, double-gameweek checks, and quantitative improvement gates
remain open. The existing xPts bonus term and release flags remain on
their current paths.

Reproduce from MY-FPL-DATA commit
`f4e207503a21b678f071f8645cbed1ae1da7d382`,
`independent_data/archive/latest.json.gz`, Git blob
`28eb9660c66ee331bb9a61ce7f33052fde18dcf8`.

```sh
PYTHONPATH=. python research/v6/fixture_bonus_validation.py latest.json.gz \
  --sha256 f9965f05c7b9b335c89a074b0a3f46efeb3c9d878d981ce09afe89932c2b40c7
PYTHONPATH=. python -m unittest discover -s research/v6 -p test_fixture_bonus_validation.py
```
