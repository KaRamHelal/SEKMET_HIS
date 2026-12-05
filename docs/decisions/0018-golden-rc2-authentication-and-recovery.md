# Golden RC2 authentication and enabled-surface recovery

Deployment-topology consequence superseded on 2026-09-03 by
[Decision 0019](0019-golden-single-live-deployment-acceptance.md). The
authentication, IAM and enabled-surface decisions remain authoritative;
references to adopting the release into a second demo deployment are
historical evidence only.

## Decision

Golden RC2 supersedes unaccepted RC1 and the separate Authority plan. It must
repair authentication and native IAM first, then every verified defective
enabled surface, before forming the final exact release.

OpenMRS Authentication owns the sole Core authentication scheme and general
browser/API authentication filter. The existing OAuth module supplies one named
Keycloak `WebAuthenticationScheme` adapter. Keycloak remains identity,
credential and SSO owner; OAuth retains claims, provisioning, exact native-role
projection, provider handling and service accounts. Authentication owns login
lifecycle, REST `401` versus browser redirect, session regeneration and truthful
success/failure tracking.

The adapter's canonical contract is Authentication's web-authentication
lifecycle. Its boundary is the existing OAuth Keycloak callback and credential.
It is necessary because unchanged assembly registers two Core schemes and causes
OpenMRS to fall back to local username/password. No fallback or alias is allowed.

Every OMOD's current native mandatory value is added to the authoritative
component inventory and no value is changed. `referencedemodata` remains
assembled and manual-only. Egyptian V2 remains a separate manual operation.

The native authorization catalogue gains a Clinical Administrator collection
backed by the existing OpenMRS Hospital Administrator role and exact native View
Administration Functions privilege. `sekmet-50` receives all active ordinary
collections including Authority Clerk, but not Authority Administrator,
developer/deployer access or default-off applications.

## Protected authorization

`HIS-0016-PCA-001` authorizes only task
`HIS-0016-GOLDEN-RC2-IMPLEMENTATION` to repair the existing SENAITE EIP Task
consumer and the persistent native-role projection required by this decision.
Missing or gone based-on ServiceRequests use the existing rejected-Task terminal
behavior; one failing Task cannot abort later bundle entries. No route, database,
queue, facade, reset, seed or direct data repair is authorized.

`HIS-0016-PCA-002` authorizes only the separately routed task
`HIS-0016-GOLDEN-RC2-INVENTORY-IAM` to activate the already-selected
Authentication OMOD in the final Ozone copy, add current mandatory/manual state
to the existing component lock, and implement the approved Clinical
Administrator collection and Golden hospital profile through existing native
roles and projection owners. It authorizes no new privilege, role granularity,
application, route, adapter, database behavior, reset or seed.

`HIS-0016-PCA-003` authorizes only task
`HIS-0016-GOLDEN-RC2-FOCUSED-REPAIRS` to remove Authentication's one remaining
final-copy exclusion and to commit Maven's exact formatter output plus two
stale test-fixture corrections reproduced on the VPS. The OAuth fixture must
mock the roles it claims; the EIP fixture must not mutate its input Task to a
terminal state before exercising revoked-ServiceRequest behavior. No
production behavior beyond the already-selected Authentication assembly is
authorized. The authorization includes the `eip_boundary` class only because
the protected boundary classifier correctly covers that single EIP test path;
it does not authorize an EIP production-source change.

`HIS-0016-PCA-004` authorizes only task
`HIS-0016-RC2-SENAITE-RETAINED-PROFILE` to make the live-proved retained
SENAITE language-profile repair reproducible. Ownership remains with the
source-built `senaite.core` default profile and Plone's native
`ILanguageSchema`; the reconciler may only invoke that profile's existing
`plone.app.registry` GenericSetup step through the deployment wrapper.

The persistent shape is the existing SENAITE ZODB registry. GenericSetup is
the only writer added to the deployment sequence; Plone request-language
negotiation and SENAITE templates remain its readers. Fresh-site initialization
is unchanged, automatic buildout profile upgrades remain disabled, and no
seed, reset, schema, migration, direct database/ZODB edit, EIP or public
contract changes. The existing ingress `Accept-Language` mapping propagates to
that native registry and then to the document `lang`/`dir`; no second cookie or
locale owner is introduced.

The operation is idempotent: exact `en,ar`, request-enabled, cookie-disabled
state skips; drift imports the native step, validates all three values before
commit and aborts on mismatch. A failed import leaves the transaction
uncommitted and can be retried. Recovery uses the same release-owned native
profile, never manual state editing. Bounded acceptance is exact registry
readback in the canonical live deployment, a fresh real-login Arabic browser
journey and the existing access/V2 invariants. The historical live proof passed
those checks after a manual invocation of the same native step.

## Consequences

- enabled-surface health is release-blocking without changing native mandatory
  boot semantics;
- frontend code changes only after a verified failure persists with the correct
  backend payload;
- one exact release is built, deployed and accepted in the canonical live
  application deployment; Golden creates no second runtime;
- source promotion, build, activation, runtime and Golden acceptance remain
  distinct evidence states.

## Discoverability contract

`docs/architecture/sekmet-authority.md` is the canonical human entrypoint for
the complete IAM composition. `contracts/sekmet-iam/manifest.json` remains the
semantic executable authority and complete path index; Git is the sole
content-integrity identity. The architecture page must identify the sole owner,
executable source, allowed mutation, convergence point and native readback for
Keycloak, OpenBao, OpenMRS Authentication, OAuth2 Login, Authority, managed
demo profiles and every active application's adapter. IAM stores no parallel
source, documentation, catalogue or parent-manifest hash ledger. A future
change updates the owning semantic inventory in the same Git revision;
documentation or code that blurs those owners is a release-blocking IAM defect.
