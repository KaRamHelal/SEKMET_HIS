# SEKMET identity, edge, and browser session

Status: accepted.

## Decision

`sekmet.example.org` owns `/login`, `/apps`, and `/authority/`.
`sekmet-clinical.example.org` owns root-mounted O3 Clinical. Credentials are
collected only by Keycloak at `sekmet-auth.example.org` in realm `sekmet`. The
launcher exposes Clinical, ERP, Laboratory, Radiology/PACS, Analytics, and
SEKMET Authority according to the authenticated user's assigned roles.

The edge proxy is an ingress and OAuth routing boundary; it does not replace
O3, OpenMRS controllers, or application subroutes. Edge TLS and nginx publish
browser ingress only. Internal service-to-service traffic uses Docker DNS.

The public Clinical boundary has one session-scoped OpenMRS `JSESSIONID` at
`.example.org` `/`. nginx normalizes new cookies and retires the superseded
host-only `/openmrs` cookie. Keycloak identity persistence is separate and does
not make the application session cookie long lived.

`returnToUrl` is a validated same-origin relative Clinical path preserved in
the server session. Portal login without it ends at `/apps`. Language is chosen
once on the portal and adapted to each application's native locale mechanism.
The canonical `sekmet-language` cookie is hyphenated, so nginx parses that exact
name from the standard `Cookie` header and accepts only `en` or `ar`; an
underscore cookie or fallback alias is prohibited. Keycloak retains its native
theme loader and production cache policy. SEKMET branding assets use a
SHA-256-prefixed filename declared through Keycloak's native
`contentHashPattern`, so changed source receives a new resource URL rather than
a parallel loader or a global cache disablement.

## Managed identity profiles

- `sekmettest` (`golden-test`) is the maximum-role technical diagnostic
  identity and may hold implementation or deployment authority required for
  technical diagnostics.
- `sekmet-50` (`hospital-admin`) is the hospital administrator acceptance
  persona. It may execute and administer ordinary hospital workflows across the
  integrated applications, but cannot manage modules, deployments, Keycloak,
  local identity stores, SQL Lab, databases, or technical security roles.

Neither profile authorizes local application password or role administration as
a parallel identity owner.
