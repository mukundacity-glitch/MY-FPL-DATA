# Vortex FPL Data points distribution and covariance candidates

`metrics.candidate_points_distributions(..., single_fixture_round=True)`
returns immutable integer score PMFs, with moments computed from those PMFs.
It uses weighted historical support in three score bands and preserves the
central 10+/15+ candidate masses. Optional same-cohort expected points
exponentially tilt the score probabilities within each band. The input mean
must be achievable on the empirical support with the fixed masses. An
infeasible mean raises so the caller can report unavailability.

`metrics.candidate_points_covariance(marginal_pmfs, aligned_residuals,
target_gameweek=gw)` takes a common sequence of earlier (gameweek, residual
mapping) rows. Rows must be complete and strictly chronological. It fits a
common centered correlation matrix, shrinks halfway toward independence and
rescales to the PMF variances. The diagonal matches those variances. The
covariance is symmetric and PSD by its Gram-matrix construction. Degenerate
marginals have zero covariance. A nonconstant marginal with unidentified
residual correlation raises. Fixture and edition attribution require a
verified upstream contract. The candidate does not combine double gameweeks.

| Retrospective GW10–15 metric | Comparator | Candidate |
| --- | ---: | ---: |
| Score CRPS, 2,766 player-gameweeks | 1.15859 | 1.15746 |
| Score log loss | 1.82659 | 1.81993 |
| Inclusive P10–P90 coverage | 91.32% | 91.40% |
| Paired residual-product MSE, 855 pairs | 77.22608 | 75.36530 |

The point comparator uses the previous shrunk empirical score PMF. The
pair comparator forces zero covariance. Pairs were chosen using the last
earlier shared fixture, with aligned residuals from strictly earlier forecast
origins. They were scored in the subsequent round even if the players did not
share the target fixture. This measures a retrospective pairing proxy. It does
not establish covariance accuracy for known future team blocks, squad risk or
double-gameweek dependence. No observed contemporaneous cutoff archives or
canonical xPts editions were used in this replay. Optional mean reconciliation
was verified separately as a mathematical contract. The retrospective
distribution gain is small and the same historical review period informed
earlier research. No new fields are connected to live bank outputs.

Reproduce from verified outcome bytes at commit
`f4e207503a21b678f071f8645cbed1ae1da7d382` under
`independent_data/archive/latest.json.gz`.

```sh
PYTHONPATH=. python research/v6/points_risk_validation.py latest.json.gz \
  --sha256 f9965f05c7b9b335c89a074b0a3f46efeb3c9d878d981ce09afe89932c2b40c7
PYTHONPATH=. python -m unittest discover -s research/v6 -p test_points_risk_validation.py
```
