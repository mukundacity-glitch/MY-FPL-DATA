# V3 player context: observed statistics, forecasts and ownership

The Phase 1 V3 readiness command supports `--with-player-context`. This adds a private, separately checksummed context bundle without rewriting the verified historical V3 archive, changing V3 mathematics, or opening release gates. It uses the exact official bootstrap and fixture capture that the V3 readiness check sees; mismatched captures, incorrect player/club joins, missing gameweeks and duplicate rows are rejected.

- `official_observations`: all verified fields implemented after the seven screenshot references, including season and per-90 xG/xA/DEFCON, starts, minutes, current transfers/price/ownership, fixture details and rolling form. `actual_points_per_appearance` is also supplied, null at zero appearances. Unsupported provider-only fields remain null.
- `research_forecast_by_gameweek`: fixture-based xMins, expected goals, expected assists and FPL xPts through GW38, using the existing private website kernel. The FDR team table is also included but is a separate research model. These estimates are never substituted for selected V3.
- `selected_v3_forecast` stays null in this context until a separate, fresh selected V3 execution is available. V3 readiness and its admissions remain unchanged.
- `official_ownership_pct` is ordinary ownership, not effective ownership. `effective_ownership_pct` is null (no verified live or representative EO cohort). An explicitly supplied settled cohort may populate only `settled_sample_eo_pct`, with cohort name, size, gameweek and observation time. The historical calculation is `100 * sum(final scoring multipliers) / sample_size`; it can exceed 100%. The earlier 3-entry GW14 test checked the calculation only and is not used as a live default.

```bash
export PYTHONPATH=fpl_vortex_core/src:.
python -m fpl_vortex_core.publishing.v3_player_context --output /tmp/v3-player-context
# For the selected-V3 gate, add --with-player-context to the existing phase1_check command.
```

The branch verifier publishes a private artifact only after a fresh official capture, source/identity reconciliation and read-back. The context does not modify the forecast formulas, other repositories, or any production workflow.
