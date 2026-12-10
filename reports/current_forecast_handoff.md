# Current forecast and decision handoff

## Status: production release blocked

The [Dec 9 MY-FPL-DATA refresh](https://github.com/mukundacity-glitch/MY-FPL-DATA/actions/runs/48326412122/job/148382626918) passed setup and regression tests, then failed at **Verify read-only model input authorization**: neither `GOOGLE_DRIVE_OAUTH_JSON` nor the three supported `GOOGLE_OAUTH_*` values were available to the runner. Model input restore and Phase 0–12 execution were skipped. Fix the authorization in this repository, not in any consumer. Do not send tokens in chat or commit them. An interactive Drive connector does not supply GitHub runner credentials.

A separate read-only check of the original Drive target found only the December 7 and 8 GW15 freezes. The December 8 manifest is pre-deadline, but Phase 7 evidence, Phase 10 decision release and Phase 11 actionability are all closed. Successful data ingestion or numeric parity does not open them. The original personal-squad decision engine also requires a fresh pre-deadline squad state; public prior picks are not equivalent. No eligibility flags were edited.

## What's implemented

`run_original_model.py <pinned-source> <legacy-output> --private-handoff <new-private-directory>` now has an opt-in capture for the complete six canonical model tables and two decision files from the same Phase 12 edition. The normal command and schedule are unchanged. It runs only the original model cells. The optional path rechecks the official planning target/deadline and requires the original snapshot schema, checksum, versions and freshness. It cross-checks fixture IDs and weekly xPts/minutes, and checks decision output identity and the squad shape against the forecast. If the original approval gate is closed, it writes a diagnostic receipt only. If these checks succeed, the private bundle is ready for **further validation**, not release. The handoff never flips production flags, writes to Drive, or executes a consumer workflow. The decision files may contain personal squad data: never commit or upload the raw handoff as a public artifact.

## Evidence and path to release

- Authenticated December 8 model sample: **679 player-gameweek rows**, **3,395 player-fixture rows**, **240 team fixtures**. For each of the 679 player rows, the archived gameweek xPts and expected minutes reconciled to the corresponding fixture rows (zero discrepancy on independent direct sums). The same archive is blocked for live use by age and upstream approval. This is arithmetic/archival verification, not a new forecast.
- Unit tests exercise closed approvals, mismatched rows, missing decisions, expired forecasts, checksum tampering and output immutability.
- Restore authorized Drive access in MY-FPL-DATA, then run the model-only handoff using the existing ephemeral workspace and real restored evidence. Independently compare the produced snapshot to fresh official fixtures and roster, prove original release approvals and full squad legality with the matching official team state, and test JSON/Parquet readback before adding a production product to the consumer catalog.
- Preserve incumbent formulas and all existing publishing workflows. Do not fall back on research or change other repositories.
