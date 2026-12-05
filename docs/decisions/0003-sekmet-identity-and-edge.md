# SEKMET identity, edge and browser session

Status: accepted. Consolidates decisions D27, D30-D35, D39-D40 and D55 after
applying later superseding decisions.

## Decision

`sekmet.example.org` owns `/login` and `/apps`.
`sekmet-clinical.example.org` owns root-mounted O3 Clinical. Credentials are
collected only by Keycloak at `sekmet-auth.example.org` in realm `sekmet`.
The launcher contains Clinical, ERP, Laboratory and Analytics.

The facade is an ingress and OAuth routing boundary; it does not replace O3,
OpenMRS controllers or application subroutes. Cloudflare and nginx publish
browser ingress only. Internal service traffic uses Docker DNS.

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

## Identity profiles

- `sekmettest` is the maximum-role golden test identity and may have deployment
  or implementation authority required by golden testing.
- `sekmet-50` is the customer/milestone hospital administrator. It may execute
  and administer hospital workflows across the four products but cannot manage
  modules, deployments, Keycloak, local identity stores, SQL Lab, databases or
  technical security roles.

Neither profile authorizes local application password/role administration as a
parallel identity owner.
