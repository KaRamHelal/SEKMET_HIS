# Provenance — `platform/openmrs-module-oauth2login`

Imported once from upstream and committed as first-party code. **There is no
ongoing relationship with the source repository**: no remote, no submodule, no
sync. Local edits are expected and will never be reconciled upstream.

| | |
|---|---|
| Upstream | `openmrs/openmrs-module-oauth2login` |
| Source URL | https://github.com/openmrs/openmrs-module-oauth2login.git |
| Commit | `fe01437c66aac7596a3eac3eac144d5a0cfd5941` |
| Pinned as | HEAD:master |
| Declared version | R2 |
| Pin rule | NOASSERTION |
| Upstream licence |  |
| Imported | 2026-08-19 |

Pin rules are defined in `tools/pin-spec.txt`; the authoritative record for
every component is `import-manifest.csv` at the repository root.

## Local change log

- 2026-09-10: preserve the authenticated user's stored ID token until the
  ordinary browser logout redirect is computed, matching current upstream
  ordering while retaining the local front-channel logout branch and its 204
  response. This prevents confirmation-prone client-ID fallback without
  copying token state or adding another logout owner.
- 2026-09-10: keep logout URL construction compatible with the assembled
  OpenMRS module classpath by using the single-value `isNotBlank` predicate
  available across the retained Commons Lang range. This fixes the route-wide
  logout linkage failure without upgrading or repackaging shared libraries.
- 2026-09-10: keep human lookup/create/update inside the existing OpenMRS
  daemon projection boundary, then perform the request's sole native user load;
  retain the native projection exception in controller logs. This corrects the
  first-login transaction/session visibility class without importing upstream
  missing-property leniency or unrelated JWKS-rotation work.
