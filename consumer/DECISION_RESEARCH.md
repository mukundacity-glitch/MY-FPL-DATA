# Decision research (no model activation)

Independent, standard-library-only sidecar. It reads the durable checksum-validated
`exports/topic3_current` edition, never edits that export or any existing workflow.
The existing live forecasting workflow and all downstream consumers remain unchanged.

New paths: `forecast_archive/decision_research/<season>/gwNN.json.gz` (pre-deadline
candidate snapshots), `reports/decision_research/<season>/` (settled per-week evidence
and aggregate), `exports/decision_research/latest.json` (next-GW analysis). The export
contains team forecasts, player ranks, and differential picks; external comparison
is explicitly unavailable unless a separate verified feed is admitted.

Pre-register top five xPts below 10% official ownership, available status,
complete fixture coverage and >=60 expected minutes. Use the same pool for
official ep_next, form and points/game, and position-matched random picks without
replacement. Calculate exact random expected points, strict weekly wins over that
expectation, a seeded random-draw win fraction, uplift and descriptive Wilson 95%
interval. Freeze picks before settlement; no ex-post replacement of missing players.
Keep model revisions separate. Official comparator observations are captured at
the archive time and may have different lead times than model generation.
Captaincy is a generic top-player comparison, not a personal squad decision.

No historic ownership is inferred, no retroactive predictions are represented as
archived forecasts, and no promotion is permitted by this report. Existing
`benchmark/historical_xpts.py` implements the three-season reconstructed challenger
benchmark (not a full selected-model deadline replay). Existing prospective
`evaluate_forecasts.py` provides 1/3/5/6/8/10-GW forecast errors. Transfer optimization
requires time-valid squad, selling prices, free transfers and chip history before
a realized net-points comparison is possible. Historical differential analysis
requires authenticated point-in-time ownership and comparable predictions.
