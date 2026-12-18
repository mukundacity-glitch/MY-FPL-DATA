# Independent model execution — Phase 3 checkpoint

Research only. This change neither selects a model in production nor alters current_predictions,
consumer/current.py, any schedule, or another repository.

- V3: existing fpl_vortex_core.publishing.current_predictions.run_live_pipeline
  (current selected draft profile); unchanged.
- V5: fpl_vortex_core.adapters.portable_v5.run_snapshot; exact website default-pool
  mathematical functions from fpl-site commit de3bb83eb2474cabe72ba56ac7510cb285323ca9
  (source archive blob b7b1f2eb62a46018d6900cd7157759f0654bbdfa).
  Its pure site_fdr admission excerpt is independently pinned as
  2b3124e27654aeeee20408e037c23462513239ef, from original blob
  01c9d5b20132aac5afa2f5501438f03672e10b1b. No FDR generation or network code copied.
- V4: a V4.6 notebook candidate has been recovered from Drive; original V4.1
  provenance and executable accuracy remain unverified. See
  [V4 recovery audit](V4_RECOVERY_AUDIT.md). No substitution or promotion.

V5 input JSON contains as_of, official_observed_at (timezone-aware ISO timestamps),
bootstrap (complete official events/teams/elements), fixtures (complete official
league schedule), and fdr (original canonical website feed). Inputs are explicitly
provided, not collected by this adapter. It uses no element summaries or manual
minutes overrides, matching the website default-pool baseline; these other website
modes are not certified by this adapter. The input must precede the official next
deadline; FDR context must match each known fixture and be fresh relative to the
declared cutoff. Unassigned future fixtures mark affected weekly totals pending.
Horizon is one to ten gameweeks, clipped at season end. Do not use historical
reconstructed snapshots as if prospectively captured.

Example (research, not production):
```sh
python -m fpl_vortex_core.adapters.portable_v5 --model 'VORTEX calibrated xPts v5' \
  --input dated-snapshot.json --output new-research-output.json --horizon 10
```
Output carries model/source/snapshot identities, original component forecasts,
fixture and weekly xPts/xMins, and research-only scope. A new output path is
required; the existing V3 edition cannot be overwritten. This is a separate
schema, not a valid input to consumer.verify_forecast's existing full V3 edition
validator. Source identity and synthetic parity tests do not establish predictive
calibration or end-to-end live acquisition. Genuine V5 input snapshots, archived
forecast origins, coverage and paired settled comparisons are still required.
