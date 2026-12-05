# SEKMET Authority portal

This is the deliberately thin hospital IT staff-onboarding and role-assignment
surface for SEKMET Authority. It renders
HTML on the server and delegates durable identity, password, session, group,
role and audit ownership to Keycloak. It has no database, Redis, queue, public
JSON API, JavaScript authorization or application-domain write path.

## Operations

The service requires `KEYCLOAK_INTERNAL_URL`, `KEYCLOAK_PUBLIC_URL`, `SEKMET_AUTHORITY_PUBLIC_URL`,
`SEKMET_AUTHORITY_CLIENT_ID` and the OpenBao-materialized
`SEKMET_AUTHORITY_CLIENT_SECRET`. It exposes `/healthz` internally and the
proxy publishes only `/authority/`, `/authority/login`,
`/authority/oauth/callback` and `/authority/logout` on the existing portal
hostname.

The `Authority Clerk` role creates a disabled Keycloak user, sets a temporary
password, assigns only groups marked `sekmet.assignable=true`, reads back the
exact state and enables the user. It can reset temporary passwords and
enable/disable ordinary users. `Authority Administrator` may additionally
create a local model by composing active supplied collections. There is no raw
role picker or user deletion.

Protected-profile members, `sekmet-50`, `sekmettest`, and every `service-account-*` user are
rejected before mutation. Keycloak fine-grained admin permissions remain the
primary enforcement boundary; the portal checks are defense in depth.

## Verification and rollback

Run `python3 tools/check-sekmet-authority-portal.py` through the static
aggregate. Runtime readback is owned by
`python3 tools/verify-sekmet-authority.py`; it checks client, group hierarchy,
assignability and health state without exposing secret values. The
separate real-operator acceptance described in the operations guide proves
fine-grained permissions and protected-user denial.
Rollback activates the previous release and restores the prior Keycloak group
snapshot through the reconciler's accepted digest workflow.


## Staff form and native onboarding

The existing account form collects username, first/last name, email and a
minimum-12-character temporary password. The employee changes it at first login.
Admitted staff checkboxes are grouped by native application; each has a short
capability description and lists every application opened. Selections may be
combined, and each section has a select-all control. Saved combinations are
separate. Technical and system roles appear only in the read-only inventory.
English and Arabic have an explicit language switch, retained language choice
and Arabic RTL layout. Employee data and native role identifiers remain intact.
A response-nonce-protected script changes checkbox state only; all admission,
CSRF, identity writes and role verification remain server-side.

Creation stays disabled until exact membership/role and existing gender/provider/
ProviderRole prerequisite readback succeeds. Membership replacement disables
first, updates existing onboarding attributes, verifies exact state and restores
prior enablement. Failure leaves the account disabled. Removing every selection
leaves it disabled. Existing native SSO owns application account/provider
provisioning and convergence at next application login. Saved combinations are
recomputed from their source collections by the existing release reconciler.
Static qualification is not proof that a native application accepted onboarding.
