# Remaining-season fixture predictions

The first verified capture covers GW15–38 of 2026/27. Official settled history is GW1–14. This is a **private research** export, not a replacement for the selected Day 3/V3 production engine and not evidence of prediction accuracy. No other repo or production workflow was changed.

- [QA receipt](../exports/remaining_season/receipt.json) and [compressed JSON](../exports/remaining_season/latest.json.gz).
- Existing pinned website kernel: per-player expected minutes, goals, assists and FPL points per fixture and per gameweek. Goals and assists are model expectations based on the existing blended rates and minutes, not observed Opta or Understat xG/xA. Future rosters and lineups are not known.
- Existing archived FDR team equations: projected goals for/against, win/draw/loss, clean sheet, league points and FDR for each team/fixture. Team assists are not estimated by this model. The two existing kernels are distinct; the player estimates are not constrained to sum to team-model goals.
- One official fixture and roster capture powers both tables; opponent, venue, fixture difficulty and kickoff come from that schedule. Blank gameweeks have no fixture, doubles retain both, missing kickoff or unassigned fixtures stay pending. Older captures are not made fresh by changing timestamps.
- The update trigger compares official fixture identities, dates, gameweek assignments, difficulties and deadlines. New fixtures, moves, settlement and daily refreshes produce revalidated exports; errors leave the last verified pair untouched.

Run and validate with Python 3.11+, Node 22.15+ or 24+, and the existing core environment:

```bash
export PYTHONPATH=fpl_vortex_core/src:.
python -m fpl_vortex_core.publishing.remaining_season --schedule-only
python -m fpl_vortex_core.publishing.remaining_season --output /tmp/remaining-season
python -m fpl_vortex_core.publishing.remaining_season --output /tmp/remaining-season --verify-only
```
