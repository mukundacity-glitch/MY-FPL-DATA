# FDR release contract rehearsal

`vortex_math.release.open_fdr_rehearsal` is a pure, read-only admission
path for the first standalone FDR migration test. The existing
`vortex_math.metrics.fdr_fixture` remains the single calculation for
canonical model-only FDR. The rehearsal does not publish or fetch files.

The caller independently pins the reviewed `vortex_math` checkout, data
commit, original forecast producer, input provider, workflow run and
attempt, and SHA-256 of the policy, planning JSON bytes and compressed
official archive. These pins belong in a verified run context. Do not
derive trust pins from the same unverified input being checked. The
runtime output records both the V6 calculation engine and the producer of
the draft input rates. The `forecast_sha256` in the embedded draft receipt
identifies a different, full forecast artifact. This path authenticates the
planning input bytes, and does not claim it downloaded or verified that
separate artifact.

The reader verifies policy, no-legacy/no-fallback controls, source/run
identity, authorized season and gameweek, FPL deadline, freshness,
fixture IDs and exact scheduled coverage against the independently
pinned official archive. It validates fixture and club identities as integers
and refuses stale, duplicate, mutated, invalid or mixed editions.
Double gameweeks retain their distinct fixture IDs. Unassigned or
undated fixture IDs are returned as pending. Blank weeks have no
invented fixture rows. The caller must render pending fields as
unavailable and use the structured `EditionError.code` for its operator
diagnostic.

The independent production engine gate currently rejects the checked-in
policy. Its future approved case requires explicit activation flags and
exact approved ref and commit. Passing it in itself does not admit a
consumer or authorize a publication. The rehearsal output is always
private and can never be used as a production grant. The source math
revision and all model validations are still subject to the
[active checklist](ACTIVE_CHECKLIST.md).

## Observed rehearsal

The [frozen report](fdr_release_rehearsal.json) replays **220** model-only
fixtures against the earlier
[standalone score-kernel reference](FDR_PARITY.md). The admission time
is a fixed pre-deadline historical clock. Goal rates, clean-sheet
probabilities and overall ratings agree exactly with that reference's
hub values. The maximum absolute win/draw/loss probability deviation from
the standalone calculation is 2.995e-10. This uses the standalone
matching-input reference, rather than the end-to-end consumer workflow
with its own data, availability and market settings. First downstream
dry run remains open.

To reproduce, read `consumer/engine-policy.json` with the SHA in the
report from the reviewed operating policy. Read
`exports/metrics_current/planning.json` and
`independent_data/archive/latest.json.gz` from hub commit
`f4e207503a21b678f071f8645cbed1ae1da7d382`. The CLI pins the published
inputs independently and fails on a changed byte. Its V6 engine reference
is the parent revision of this rehearsal, whose FDR formula is unchanged.

```sh
PYTHONPATH=. python research/v6/rehearse_fdr_release.py engine-policy.json planning.json latest.json.gz
PYTHONPATH=. python -m unittest discover -s research/v6 -p test_release_rehearsal.py
```
