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
