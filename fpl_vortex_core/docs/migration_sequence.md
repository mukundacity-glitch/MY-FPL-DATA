# Master Engine setup and sequential migration

Status: shadow only; no existing schedules or production pipelines changed.
Do not delete or overwrite legacy code, old output, or historical evidence.
New consumers must not use old forecast exports, seed data, old generated
graphics, or old audio as a fallback. Historical data is retained for training
and explicitly labelled retrospective content; approved static branding may
be reused. A fresh graphic may depict historical results if explicitly requested.

1. Finish MY-FPL-DATA: verify point-in-time archives, implement all model
   adapters, preregister player/decision gates, run matched walk-forward tests,
   select winners, complete season rules, JSON/Parquet publisher and checksums,
   finish voice synthesis/PCM alignment, approve and test new templates.
2. Shadow test and release the canonical data package only after gates pass.
   Confirm atomic latest pointer, immutable artifacts, version and freshness.
3. Migrate FPL FDR; compare team forecasts and all three planning boards.
4. Migrate Day 1; verify narrative, rendered MP4 and private upload.
5. Migrate Day 2; remove forecast overrides from active path only.
6. Migrate Day 3; verify private personalized decisions, transfers and chip rules.
7. Migrate WC-FH and XG-DEFCON; verify constraint optimization and graphics.
8. Migrate FPLVORTEX website, preserving frontend behavior.
9. Migrate Shorts and Telegram independently; protect schedules.
10. Add universal script-to-video workflow last, with strict script fidelity.

For each stage: pin snapshot and versions, render in a clean run workspace,
validate raw metrics against canonical snapshot, verify new render receipt
and actual file digest, run regression and integration tests, review then
activate. Keep old source inactive as an audit reference. Do not publish
on failed gates or automatically substitute old generated media.

The initial freshness default is 12 hours, configurable up to 24 hours in
the policy helper; confirm with real refresh cadence before deployment.
The admission helper is for upcoming pre-deadline forecast products.
Retrospective/live/incomplete gameweek content needs a separate, explicit
observation freshness contract; do not mislabel it as a pre-deadline forecast.
This scaffold does not yet wire any production consumer or prove audio/visual
parity. The test suite uses synthetic receipts, not actual rendered media.
