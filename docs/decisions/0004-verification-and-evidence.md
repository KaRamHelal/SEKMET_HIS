# Verification and evidence

Status: accepted.

## Decision

Failures are repaired by reproducible class. The sequence is: reproduce,
identify the shared owner, enumerate affected consumers, repair the narrow
common cause, add or strengthen an executable invariant, rerun the exact
failure and affected downstream behavior, and form one candidate containing all
compatible fixes.

Mocks and test infrastructure must follow production exports and lifecycle.
They may not alter runtime behavior, production dependency selection, routing,
authentication, or packaging to satisfy a test.

Static validation, build, candidate, activation, runtime, browser, and
propagation evidence are separate layers. A lower layer cannot certify a higher
one. Release acceptance verifies intended functionality across the six
cross-surface workflows (`W1`–`W6`) and applicable frontend acceptance matrices
against one exact release candidate using the `sekmet-50` hospital
administrator persona, then records immutable source, release manifest, and OCI
image digest provenance. Operational backup/restore and disaster recovery are
documented separately as deployment operations.

Direct interactive verification in a clean Chrome profile with real SSO login
is the primary authority for redirects, cookies, responsive layout, and
rendered-surface behavior. Playwright E2E specifications are complementary
diagnostics. Synthetic cookie or token injection cannot replace real browser
verification.

## Consequences

- Tests may expose production defects but cannot define new product behavior.
- A diagnostic suite may preserve non-blocking failure visibility without
  forcing a fabricated zero exit code; the artifact carries the verdict.
- Known same-class failures are batched into a single release candidate rather
  than patched piecemeal against a live runtime.
- Release provenance distinguishes source revision, release manifest, and
  immutable OCI image digests.
