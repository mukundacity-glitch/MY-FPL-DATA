# Phase 3 market evidence and timing

## Acceptance

- Historical closing consensus: 150/150 official settled fixtures, 20 clubs, GW1–15; source dates, UK kickoff times, club identity, final score identity and immutable observed xG source checksums. Score fields are identity checks only, never market-fit features.
- Independent regression and live evidence run 49602824572: 57 tests passed. Original frozen Vortex GW15 forecast paired to 10 closing-market fixtures (20 team sides); Vortex xG MAE 0.6466753553595171 and RMSE 0.8443290962457067; market MAE 0.6570496498778917 and RMSE 0.8072257933091572. Sample is small; unequal market/forecast information times; no promotion.
- Strict pre-deadline archive: Football-Data.co.uk free periodic upcoming-fixtures CSV (https://www.football-data.co.uk/fixtures.csv; provider description https://www.football-data.co.uk/matches.php). Capture actual retrieval time, require official exact fixture identity and pre-deadline retrieval, preserve raw selected decimal odds, fit outputs, source file hash, checksum-verified immutable objects and receipts. Identical source content does not inflate its first observation time. Provider individual quote timestamp unknown; periodic consensus not a live quote. No paid calls or new credentials.
- At validation time, GW16 0/10 upcoming quotes and zero strict historical paired observations; no invented values. Historical closing odds cannot be reclassified as pre-FPL-deadline observations.
- Selected forecast archive is read from MY-FPL-DATA main only. Historical and strict pairs separately reported; no modification of original selected forecast equations. Source timestamps are rechecked when reading receipts. Missing coverage stays explicit.
- Official feed retry: bounded recapture without changing 30-minute source age or four-minute skew limits. Failure preserves existing verified files, not a synthetic fresh snapshot.

Automatic capture uses existing master refresh cadence, not the free data provider's exact release time. Some rounds can be missed if the provider publishes after the deadline or between checks. No promise of complete forward coverage. Source availability, production export and future successful archive ingestion must be checked independently.
