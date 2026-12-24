# Phase 3: coherent minutes and start probabilities (research candidate)

The existing point forecast supplies unconditional xMins, an appearance estimate and a 60-minute estimate independently of the more recent start candidate. Replaying the December 18 GW16 predeadline V6 edition against prior data showed 144 of the 467 eligible start estimates exceed the archived appearance probability; 50 archived minute/event triplets violate feasible expectation bounds. These are coherence violations, not proof of inaccurate player point forecasts.

`metrics.candidate_joint_minutes_distributions(history_by_player, expected_minutes, target_gameweek, single_fixture_round=True)` supplies an opt-in joint empirical PMF over (integer minute, verified start flag) states. A fixed prior weight 0.5 and recency half-life 1.5 (from earlier start research; not selected on GW16) plus exponential tilting preserve each canonical unconditional xMins. All probabilities derive from that one PMF. `P(start)` and `P(60+)` are at most `P(played minutes > 0)`. For each marginal the exact mean and bounds are validated. Unknown cold-start, missing cohort, unsupported support, unallocated doubles and future/duplicate history are rejected rather than invented. This is not a minutes-injury forecast or point-risk joint model. Card-only appearances require separate attributed discipline data for autosub scoring.

## Results (research only)

Pinned predeadline archive SHA256 `7d3a8082...`, archived GW16 forecast `dcab3ad6...` issued December 18 20:55 UTC before December 19 11:00 deadline, settled GW16 archive `174ba601...`; full digests and fold details are in `joint_minutes_report.json`. Candidate code developed after GW16 settlement, so independent held-out outcomes replay is retrospective, not prospective issuance. GW10–15 replays use strictly earlier eligible rounds and neutral historical injury context (2,766 matched player-weeks); 467 prior-appeared players in GW16, 216 forecast players without qualifying earlier appearance excluded, not zero-filled. Rerun `PYTHONPATH=. python research/v6/joint_minutes_validation.py <prearchive.gz> <original-provisional.gz> <settled-archive.gz>`.

| Metric (Brier, lower better) | GW10–15 reference | Joint | GW16 reference | Joint |
|---|---:|---:|---:|---:|
| Start | .13850 | .15413 | .12938 | .12067 |
| Any playing minutes | .17066 | .13832 | .14297 | .11926 |
| 60+ minutes | .18193 | .15944 | .14848 | .13331 |

No joint mean or event-order violations. Appearance and 60+ discrimination improve in this review, but start Brier worsens over six historical rounds (.13850 → .15413) and start log loss worsens in both review and GW16. GW16 improvement alone is insufficient evidence. Do not activate this candidate. The current unconditional xMins can force extreme probability at endpoints; a better joint model needs earlier availability and actual minute calibration, tested on independent future origins. All 52 V6 research unit tests passed; production forecast and flags remain exactly unchanged. No global or rank calibration claim.
