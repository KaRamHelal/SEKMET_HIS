# Keycloak native logout reconciliation

Date: 2026-08-30  
Status: accepted  
Authority: Project maintainers, authorization `HIS-0013-PCA-001`

## Authorization

Authorization `HIS-0013-PCA-001` covers the protected task
`HIS-0013-KEYCLOAK-NATIVE-LOGOUT-RECONCILIATION-V2` to project the existing
SEKMET clients' canonical native Keycloak logout settings into retained realm
state. The bounded path envelope and persistent-data class are recorded under
`HIS-0013-PCA-001` in `contracts/ozone-protected-boundaries.yaml`.

The clinical client must return to the existing shared `/login` language
selector. ERP, Laboratory and Analytics must return to their existing native
application entry points. The task may not add a route, redirect alias, logout
service, application adapter, locale owner or credential.

## Ownership and state analysis

- Keycloak remains the sole identity and authenticated-session owner. The
  existing `tools/reconcile-sekmet-identity.sh` remains the only retained-realm
  projection owner; the versioned realm JSON remains the cold-import template.
- The change updates only existing Keycloak client representation fields:
  `frontchannelLogout`, `frontchannel.logout.url` and
  `post.logout.redirect.uris`. It adds no database, table, column, schema,
  migration, client, realm, user, role, credential or secret.
- Keycloak reads these fields during its native front-channel and RP-initiated
  logout flows. The four existing applications consume the resulting native
  logout callbacks. No EIP, CDC consumer, synchronization route, analytics
  stream, offset, retry queue or ordering contract reads this state.
- Cold realm import already declares the settings but does not run when the
  retained realm exists. The existing idempotent reconciler therefore performs
  one merged nested client update through Keycloak's supported administration
  API, preserving unrelated retained client attributes. There is no Liquibase,
  SQL, seed/reset owner or other migrator in this path.
- Upstream input is the fixed authenticated-session language chosen at the sole
  `/login` selector. Downstream behavior is limited to clearing each native
  application session and returning to the already-owned entry point; the
  clinical return enables the next login to choose another language.
- A failed or partial projection leaves the current reproducible
  `invalid_redirect_uri` logout failure. Rerunning the idempotent reconciler is
  the recovery path. Rollback is the prior client attributes through the same
  native Keycloak administration boundary; no retained clinical or business
  data is transformed.

## Verification

The task must pass the existing reconciler fixture, the SRX static aggregate,
exact-release provenance and runtime gates, a read-only inventory of all four
retained client settings, and the permanent English and Arabic W1 browser
flows. The Arabic flow must prove coordinated logout returns to `/login`; a
container-health result or successful authentication alone is insufficient.

## D161 laboratory redirect correction

The pinned native `ftw.oidcauth` owner derives SENAITE's
`post_logout_redirect_uri` from the Plone navigation root. Live evidence on
2026-09-16 proved that this is the public laboratory host root, not its
`/senaite` base path. Keycloak correctly rejected the earlier retained
`/senaite`-only allowlist as an invalid redirect and left the browser at the
logout endpoint.

Decision D161 therefore aligns only the laboratory client's existing
post-logout allowlist with `${SENAITE_PUBLIC_URL}` in both the cold realm and
retained reconciler. Its root/base/admin URLs, callback, front-channel logout,
roles and native SENAITE implementation remain unchanged. This is a correction
to the native entry-point projection, not a new redirect route or logout owner.

## V3 task identity

Authorization `HIS-0013-PCA-002` supersedes PCA-001 for task identity
`HIS-0013-KEYCLOAK-NATIVE-LOGOUT-RECONCILIATION-V3`, preserving the exact
intent, persistent-data class, seven-path envelope, analysis and acceptance
conditions above.
