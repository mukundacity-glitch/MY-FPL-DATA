# Phase 1 execution status

Only this master-engine branch is in scope. No downstream changes or merges.

- Preserve original brand gold #CDA228, green #84D21C, cyan #14BFD1 and source-derived voice profiles.
- All new landscape productions must be native 3840x2160, constant 40 FPS, full-screen with no upscaled lower-resolution canvas, crop-to-fit or artificial framing. Vertical Shorts remain separate. These are locked requirements, not verified render output.
- The independent archive's status records 140 completed fixtures through GW14. This is historical outcome coverage, not evidence of historic availability.
- Copied five byte-identical prospective forecast/outcome pairs for GW10–14 from the existing website archive. Raw gzip CRC and recorded forecast/outcome identities and timestamps were inspected. Current sample misses 884 player predictions. Preserve nulls.
- Archived Vortex and contemporaneous official epNext compared on the same 2,484 player/gameweek observations; two revisions separately reported. Results are preliminary and nonpromotable. No real team, player-candidate walk-forward, or decision benchmark completed.
- Offline reproduction: PYTHONPATH=fpl_vortex_core/src python -m fpl_vortex_core.benchmark.archived_player --root .
- Run regression suite: PYTHONPATH=fpl_vortex_core/src python -m unittest discover -s fpl_vortex_core/tests -v
- Outstanding: original-source archive and executable adapters (FDR, Day1/2/3, WC-FH, TS), independently verified point-in-time history and official outcomes; all benchmark gates and horizons; frozen candidate thresholds; JSON/Parquet publisher; fresh audio/alignment, graphic library and end-to-end validation.
- Production release remains disabled. No downstream activation until Phase 1 acceptance.

## Additional progress
- Original Day 1 script and selected FDR/Day 2/Day 3/WC-FH mathematical sources archived by matching Git blob identity; notebook archive still partial.
- Team/player/decision thresholds preregistered for unseen benchmark data. No family promoted.
- Atomic JSON shadow exporter and eight locally passing synthetic publisher tests. No production pointer and no Parquet exporter yet.
- Raw FDR challenger adapter and six locally passing synthetic contract tests; actual NumPy/SciPy archived-model integration and point-in-time performance not yet verified. See fdr_shadow_status.md. Archived 130-fixture reconstructed report failed challenger selection; zero actual prospective scored fixtures in that report. Do not promote.
- Install optional FDR dependencies with `python -m pip install -e 'fpl_vortex_core[fdr]'` and execute from the repository root. This does not alter existing production jobs.
- Only MY-FPL-DATA is writable; all other repositories read-only. Stop before Day 1 (Phase 03); do not declare Phase 1 or 02 complete until the acceptance evidence is available.

## Checklist 07 — release policy hardening
- The standalone pre-deadline guard now requires a nonempty trusted roster of individually fresh point-in-time current sources. A fresh wrapper cannot hide a stale source. Empty source limits fail closed until ingestion is verified and configured. Legacy training sources are separate.
- Render verification now hashes actual nonempty regular-file bytes, rejects symlinks, future-dated receipts, cached origins and mismatched run/snapshot identity. Actual audio/video QA is separate.
- 25 local targeted tests passed (6 existing, 10 current-source, 9 media byte tests). Tests use synthetic inputs; the existing release test was run using the relevant settings subset. The full production path is not integrated, and live/incomplete gameweek review needs its separate contract. Do not activate production or mark end-to-end enforcement complete.

- Added separate live/incomplete-GW admission; verifies exact trusted fixture coverage, review times, result status, and completed-vs-remaining flags; all 12 new synthetic review tests passed (37 targeted tests total). Standalone policy implementation complete; real ingestion source roster, schedule and end-to-end release wiring remain validation dependencies under items 10 and 18. No production activation.

## Checklist 08 — registered legacy mathematical sources
- All three original notebooks (79 code cells) retrieved, original SHA-256 verified against provider metadata, archived with outputs/metadata stripped and six standalone legacy PNGs redacted; sanitized file hashes verified against local bytes. Original notebooks unchanged.
- Original Day 1, FDR incumbent and challenger, WC-FH, DEFCON, local mathematical/ingestion sources, and current website TypeScript candidates now archived with pinned source receipts. Archived source families are reference-only, never a production fallback.
- Archive index covers 130 files; seven local integrity regression tests passed. Full-tree index checked against GitHub. Executable dependency closure and old website revision mapping are explicitly not certified and belong to item 09 and model validation.

## Checklist 09 — adapter checkpoint (partial)
- Official archived ep_next comparator now requires checksum-valid original/point-in-time evidence, a target deadline and gameweek, pre-deadline chronology, unique player identities and finite values; missing predictions remain excluded, never imputed.
- Walk-forward harness rejects evidence explicitly targeting a different fold deadline before any prediction or settlement. Equivalent timezone offsets are admitted.
- Eleven targeted local synthetic tests passed; all four changed source/test Git blob identities matched the tested bytes. Full repository suite and actual historical integration have not been rerun in this session.
- Commits: 955f0eb76ce36fbb4272846030f49254eb87a0e1, e2bc4c60efe4d8256482a2a9b4c7b9e5c776245d, e7eaf456d5098418644a1b026c02ba7a4e6c152e, e164516cba1a90aa16e64f3cba1488bea7a1434f.
- Next: executable source adapters for Day 1/2/3, WC-FH, website TypeScript and actual archived FDR integration; verify source dependency closure and point-in-time input parity. Do not promote a model or activate downstream production. Checklist 09 remains incomplete.
