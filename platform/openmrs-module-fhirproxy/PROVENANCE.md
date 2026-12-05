# Provenance — `platform/openmrs-module-fhirproxy`

Imported once from upstream and committed as first-party code. **There is no
ongoing relationship with the source repository**: no remote, no submodule, no
sync. Local edits are expected and will never be reconciled upstream.

| | |
|---|---|
| Upstream | `mekomsolutions/openmrs-module-fhirproxy` |
| Source URL | https://github.com/mekomsolutions/openmrs-module-fhirproxy.git |
| Commit | `7bfbbfbae178418589e7453d4013c40a7297b733` |
| Pinned as | HEAD:main |
| Declared version | 1.1.0-SNAPSHOT |
| Pin rule | R2 |
| Upstream licence | MPL-2.0 |
| Imported | 2026-08-19 |

Pin rules are defined in `tools/pin-spec.txt`; the authoritative record for
every component is `import-manifest.csv` at the repository root.

## Local change history

- 2026-09-03: replaced the inherited GET/read-by-id delegation with the
  authenticated form-encoded POST `_search` contract required by the RC3 Odoo
  price and availability projections. Request method, body, content type and
  Accept are forwarded without logging patient context; hop-by-hop response
  headers are removed.
