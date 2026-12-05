# Changelog

## 1.1.0.0.1-SNAPSHOT - HIS-0025-D-35

- Forward only the form body of a delegated `_search`. The servlet merges URL
  query parameters into the parameter map ahead of body values, and the O3
  fetch client appends `_summary=data` to every FHIR URL, so the proxy passed a
  parameter the `fhir-odoo` facade rejects (`SRX_READ_PARAMETER_UNSUPPORTED`).
  Exactly the query-string values are dropped; repeated body values survive.

## 1.1.0-SNAPSHOT - SEKMET RC3

- Restore the imported Ozone proxy's parameter handoff across its internal
  servlet dispatch for form-encoded POST searches. Re-encode parsed values once
  so Invoice, price and inventory searches retain their body after an earlier
  servlet filter has parsed it, including repeated parameters.
- Authenticate before FHIR Proxy interception by making the assembled
  Authentication module aware of FHIR Proxy. OpenMRS prepends later-loaded
  module filters, so the former FHIR Proxy requirement inverted execution and
  observed an unauthenticated OpenMRS context for OAuth bearer calls.
- Add the authenticated, privilege-gated `Invoice/_search` delegation to the
  existing `fhir-odoo` boundary.
- Bound outbound connection and request duration, concurrent admissions,
  request rate and request-body size.
- Require Initializer 2.12.0 and fail module startup when any release-owned
  resource privilege or canonical admission/timeout value is missing.
- Forward only the bounded request-correlation header and allowlist safe
  response headers; never forward cookies or server disclosure.
- Retain the canonical form-encoded POST `_search` contract and reject GET,
  read-by-ID and compatibility routes.
- Keep immutable Java/JSON formatting validation while excluding Maven-derived
  `target/` trees, including release cache-lineage metadata.
