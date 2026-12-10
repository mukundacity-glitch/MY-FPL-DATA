# Private automatic refresh and effective ownership

## Verified in a fresh rehearsal

- The private team and player jobs both fetched official FPL data, froze
  independent GW15 shadow forecasts before the deadline, and wrote a
  verified JSON/Parquet team bundle. No GW15 actual results had settled.
- A separate comparison used one official capture for its team, player,
  and generic decision tables. This does not fuse independently sampled
  forecasts or substitute this comparison for selected V3.
- The selected V3 readiness gate deliberately refused release: the archived
  roster does not match live FPL, fresh V3 was not regenerated, and the
  full current decision set was not verified. No production change.
- Transient official GET failures retry at most twice, without weakening
  the response age/skew checks. Auth/access errors, rate limits, and a
  provider Retry-After do not get retried. Repeated network failures are
  recorded as a blocked receipt rather than substituted with cached input.

[Machine-readable run evidence](../historical_evidence/phase1_validation/automatic_refresh_rehearsal_dec09.json)

## Effective ownership

`fpl_vortex_core.decision_engine.effective_ownership.aggregate` accepts an
explicit anonymized cohort and independently verified settled gameweek.
It distinguishes squad ownership, scoring-lineup share and EO; EO is the
sum of final FPL scoring multipliers divided by the number of sampled
managers, multiplied by 100. It uses final recorded multipliers, not guesses
about captain replacements or chip use. It does not make network requests.

A real GW14 integration smoke test reconciled 45 public pick rows from
three entries. No manager identities or raw picks were committed.
This is not overall, top-10k, or projected EO; a sufficiently defined,
representative cohort and repeatable permitted sample are still needed.

[Anonymous smoke-test evidence](../historical_evidence/phase1_validation/eo_settled_cohort_smoke.json)
