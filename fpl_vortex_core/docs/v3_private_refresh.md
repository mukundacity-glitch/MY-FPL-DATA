# Private V3 refresh: producer inputs before Day 1 integration

This first producer stage is deliberately **not a selected V3 forecast release**.
It captures one coherent official FPL roster/fixture/history snapshot and
comes out with (1) role and original Phase 10 model availability inputs;
(2) original V3 BPS fitting inputs derived from the same settled history; and
(3) target fixtures. Every member is hash-checked on read-back. It uses no Drive,
publishing API, consumer credentials, or mutable local model state.

The next stage still needs the complete pre-deadline fixture/team context,
player rates/rest/roles, original joint bonus and fixture-scoring model,
matching decision exports, and the production admission checks on the full
output. Do not enable a consumer or flip production_release_enabled merely
because this stage or the shadow replay passed. The existing social refresh
uses pinned Day 1 V2.2 and can post; it is not the V3 producer.

## One request, one private forecast

- The future forecast-only workflow belongs in MY-FPL-DATA. It accepts an
  explicit requested season and next official GW, then re-resolves the actual
  deadline and rejects a request that no longer matches.
- A queued build must check for an already approved, compatible result for the
  same official input fingerprint before computing. A workflow concurrency
  group serializes jobs but alone does not deduplicate requests. Do not reuse
  stale output, a partial build, a raw snapshot, or a failed run.
- Once validated, expose only an immutable approved data bundle and its verified
  source/provenance checks in MY-FPL-DATA. Day 1 reads that bundle with the
  existing repo-scoped Contents Read credential if the release is delivered
  via Contents; master runner secrets and private artifacts stay upstream.
- A public repo cannot use a private GitHub reusable-workflow target directly.
  The one-click Day 1 path will need an explicitly authorized, narrowly scoped
  GitHub Actions dispatch credential for the private workflow, separate from
  the existing read token. Do not add it or relax repo access as part of this
  input-stage test. Day 1 and every other consumer remain unchanged here.
- Forecast consumers can adopt the same request-and-verification contract
  after Day 1. Stats-only jobs need the master observation product, not an
  unnecessary V3 run.

The preview workflow runs tests on PRs. Live input capture and artifact
retention are manual and restricted to the private repository. It has no
publishing, upload-to-platform, or release activation path.
