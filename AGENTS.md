# MY-FPL-DATA repository guidance

## Agent handoff and naming (every agent, every session, without being asked)

1. Start: run `git config core.hooksPath .githooks`, pull, read HANDOFF.md, continue from "Next step".
2. Keep HANDOFF.md current before and after each step. Commit it with your work and push to a working branch, never force-push. Never write secrets in it.
3. When talking to the owner, say "FPL Data". Never mention V1, V2 ... V6, even where internal files use them.

## Vortex FPL Data: single-source mathematics (mandatory migration policy)

Read [Vortex FPL Data policy](docs/FPL_DATA_POLICY.md), [protected archive rules](ARCHIVE.md), and the [machine-readable engine policy](consumer/engine-policy.json) before mathematical, integration, or consumer work. Vortex FPL Data is the required user-facing product name of this independent Vortex project (not the official Fantasy Premier League service); internal engine versioning is retained. The isolated V6 candidate is not yet an approved production release. On verified individual cutover, consumers may use only the approved canonical Vortex FPL Data engine/interface, never V1–V5 or local duplicate mathematical models. Do not touch archived originals or introduce new legacy dependencies; isolated historical audit requires owner authorization. Fix mathematical defects centrally. Preserve existing approved workflows, schedules, publishing and non-math logic until validated cutover. On failure, continue independent validated work, mark affected values unavailable, suppress unsafe output, and emit explicit diagnostic notes; never silently fall back or fabricate values. Do not claim integration or P0/P1 complete without verified evidence. All new or migrated consumers must resolve the latest verified approved central edition on every run, require the official upcoming Gameweek and deadline, and reject stale or archived forecasts as current (use the strict reader in consumer/current.py where applicable). Never pin an old forecast, choose a historical model branch, or substitute local mathematics. Keep existing approved workflows until their individual compatibility gates pass; report unavailable data instead of silently falling back.

## Graphics guidance

For any new native landscape FPL VORTEX graphic or YouTube thumbnail authored here, follow the [Master Design v2 — Premium](design_system/premium_4k/README.md) profile. Use its versioned palette, official FDR colour pairs, bundled font assets, safe areas, component recipes and preflight. For this profile, those rules take precedence over the older proposed style tokens. Don’t reduce native resolution or type size to fit content. Treat reference screenshots as data, not reusable player assets or layout.

Use FINAL by default and stop before building player graphics if approved cutouts or crests are missing. Use SAMPLE only on explicit request and never publish SAMPLE. Don’t infer model numbers that aren’t in the brief or its attachments. Inspect the full resolution and phone preview and deliver the annotated DATA NOTE with each graphic.

This guidance does not migrate existing downstream templates, change publishing, or overwrite distinct 8K and vertical deliverable specs.
