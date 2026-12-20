# Vortex FPL Data haul probability candidate

`metrics.candidate_haul_probabilities(history_by_player, gw, single_fixture_round=True)`
returns 10+ and 15+ FPL points probabilities for each player in one previously
appeared cohort. Submit chronologically ordered settled single-fixture
observations, verified points, minutes, xG and xA. An absent observation remains
absent. The two estimates use one cohort and enforce
`0 <= P(15+) <= P(10+) <= 1`.

The 10+ estimate blends the previous shrunk recent hit rate with the existing
opportunity and attack score scaled to the historical 10+ prevalence. The
existing P15 estimator uses the same opportunity score and caps each P15 at the
new P10. Selection uses GW4–9 and requires both P10 scores to improve and both
P15 scores to be at least as good as the previous capped candidate. Among those
options the lowest three-class log loss wins. The training winner gives the
opportunity component 75% weight.

| GW10–15 review | Prior shrunk/capped approach | Joint candidate |
| --- | ---: | ---: |
| 10+ Brier | 0.03159574 | 0.03122776 |
| 10+ log loss | 0.14139988 | 0.13601201 |
| 15+ Brier | 0.00394624 | 0.00394624 |
| 15+ log loss | 0.02453848 | 0.02453848 |
| Three-class log loss | 0.15463256 | 0.14790771 |

The review covers 2,766 matched player-gameweeks, including 91 reaching 10+
and 11 reaching 15+. The largest P15 change from the previous capped
candidate across review cohorts is zero. The older entirely empirical P15
baseline has Brier 0.00405654. The three classes are below 10, 10–14, and 15+.

The replay admits earlier rounds with all fixtures kicking off at least six
hours before the target deadline. It uses retrospective settled rows. No
contemporaneous timestamped source captures are available for these estimates
and this period was used by previous research. Independent, prospective
validation and handling of first appearances and double gameweeks remain
release gates. This opt-in interface is research only. It supplies thresholds,
while whole points distributions and covariance require separate validation.

Replay using `independent_data/archive/latest.json.gz` from MY-FPL-DATA
commit `f4e207503a21b678f071f8645cbed1ae1da7d382`. Git blob
`28eb9660c66ee331bb9a61ce7f33052fde18dcf8`.

```sh
PYTHONPATH=. python research/v6/haul_ladder_validation.py latest.json.gz \
  --sha256 f9965f05c7b9b335c89a074b0a3f46efeb3c9d878d981ce09afe89932c2b40c7
PYTHONPATH=. python -m unittest discover -s research/v6 -p test_haul_ladder_validation.py
```
