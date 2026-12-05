# Verification and evidence

Status: accepted as amended by HIS-0002 D64 on 2026-08-27. Consolidates
decisions D26, D28, D32, D34, D37, D39, D41, D52, D54 and D56-D61.

## Decision

Failures are repaired by reproducible class. The sequence is: reproduce,
identify the shared owner, enumerate affected consumers, repair the narrow
common cause, add or use an executable family invariant, rerun the exact
failure and affected downstream behavior, then form one candidate containing
all known compatible fixes.

Mocks and test infrastructure must follow production exports and lifecycle.
They may not change runtime behavior, production dependency selection, routing,
authentication or packaging to satisfy a test.

Build, candidate, activation, runtime, browser and propagation evidence are
separate layers. A lower layer cannot certify a higher one. The milestone uses
`sekmet-50` and the six cross-surface workflows. The reduced HIS-0011 beta
acceptance verifies all intended current functionality against one exact
candidate and then records immutable source, release and GHCR image identity.
Full test-debt recovery, deterministic replay and isolated cold reconstruction
are deferred. Operational backup/restore and disaster recovery remain outside
golden software configuration.

Direct local system Chrome with a fresh normal profile and real login is the
primary authority for redirect, cookie and rendered-surface behavior.
Systemwide Playwright is complementary. Synthetic cookie/token injection and
VPS-side Playwright cannot replace the primary journey.

## Consequences

- Tests may expose production defects but cannot define new product behavior.
- A diagnostic inventory may preserve failures without being a release gate;
  its artifact, not a forced zero exit code, carries the verdict.
- Tests or static gates unrelated to a reproduced intended-functionality
  failure cannot delay HIS-0011; beta does not turn a skip into proof.
- Known same-class failures are batched before deployment; successive partial
  live fixes are not an investigation method.
- Golden receipts distinguish application source from the evidence-only Git
  revision and pin the accepted active release and OCI digests.
- Large GitHub/GHCR publication originates from the VPS.
