# Phase 4: common mathematics evidence and selection

Status: research gate, no production promotion. Baseline main a2ceefc239df6a603f5583b206117c48881faf79.
Do not treat the old selected shadow profile or a central forecast edition as mandatory.

## Existing evidence and rules

- GW15 selected V3 forecast and settlement: pinned archive; recompute exact existing report.
- GW15 older website shadow: compare to its own contemporaneous official ep_next baseline
  using the same official settlement. Its timestamp and identity differ from selected V3:
  this is NOT a V3/V5 head-to-head or a portable V5 accuracy result.
- OpenFootball 10-season team-only replay: recompute the original fixed chronological
  training/validation/holdout split. No season-rule or full FDR equivalence implied.
- V4: a V4.6 notebook candidate was subsequently recovered from Drive; the
  standalone original V4.1 source and matched accuracy evidence remain
  unverified. See [V4 recovery audit](V4_RECOVERY_AUDIT.md). Do not promote it
  or prevent unrelated research.

## Prospective pair

Capture official bootstrap, schedule and settled history once using existing coherent
role-evidence ingestion. Calculate V3 with its original provider and team math,
and V5 with its original website FDR feed and default-pool kernel. Both share the
official inputs and cutoff; model-specific inputs are different and explicitly
identified, not forced into an unnatural hybrid. The public FDR feed is a research
input only; this does not introduce a dependency in any existing production workflow.

Match every fixture/player/team key for the common ten-GW horizon and reconcile weekly
totals. Record cutoff, source hashes, provider commit, model IDs and calculation timestamp.
Output only generic research predictions and provenance, no personal manager inputs.
The PR-only workflow has read-only contents permission, no scheduled trigger, no secrets,
and no commits or publishing. It does not modify any existing workflow.
The paired artifact expires after seven days; preserve its exact authenticated bytes
before expiry if it is needed for later settlement. Never reconstruct an expired
pre-deadline artifact from later inputs.

After official settlement, authenticate the paired artifact digest from the pre-deadline
run log, then use consumer/phase4_paired_score.py with the existing settlement archive.
Keep each origin and horizon separate. Missing, pending or changed fixture coverage
is counted. Score both models on identical complete cohorts; compare official ep_next
only on the subset with a captured baseline at horizon one.

## Selection criteria

Retain existing incumbents until the existing benchmark/promotion.py component gates
are satisfied: authenticated point-in-time evidence, complete matched coverage,
1/3/5/6/8/10-GW horizons, minimum sample sizes, position-specific nonregression,
paired confidence intervals with moving-block resampling, and multiple seasons.
Separate xPts, minutes, team probabilities, DEFCON, FDR and decision utility.
Retrospective results and numerical parity are not proof of prospective superiority.
A single prospective origin cannot select a winner; a successful computation
before the deadline is not a scored forecast. No automatic promotion.

The eventual website migration must use locally installed, pinned mathematical code.
Do not use a new compulsory upstream forecast file or new network dependency.
A code-only move of the unchanged website incumbent is distinct from selecting a
better common model and requires its own exact-output and production regression gates.
Existing website, publishing and other repositories remain read-only for Phase 4.
