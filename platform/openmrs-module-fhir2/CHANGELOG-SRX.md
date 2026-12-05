# SRX change log

## Unreleased

- `4.2.0.0.3-SNAPSHOT`: `ServiceRequestTranslatorImpl` sets
  `ServiceRequest.priority` from native `Order.urgency` (STAT to `stat`,
  ROUTINE and ON_SCHEDULED_DATE to `routine`) (HIS-0028 D11).

- `4.2.0.0.2-SNAPSHOT`: `DeclaredRevIncludesInterceptor` stops the
  CapabilityStatement advertising `searchRevInclude` for resources whose
  provider declares no reverse includes (HAPI 5.7.9 synthesized a server-wide
  list the server then rejected with HTTP 400).

- Advance the source-built module family to downstream numeric revision
  `4.2.0.0.1-SNAPSHOT` after carrying the exact Spotless/license output exposed
  by the focused root-reactor lifecycle; no application behavior or dependency
  changed.
- Classify native DiagnosticReports as LAB or RAD only from one exact Test or
  Imaging Order, validate exact-order imaging report content, and lock FINAL
  imaging reports and their deterministic narrative Observations.
- Preserve a client-supplied Observation UUID only for a validated exact
  Imaging Order-linked Radiology-results narrative while retaining normal
  server-assigned create identity for every other Observation.
- Extend the existing read-only ServiceRequest owner across mapped native
  ServiceOrder subtypes, including ReferralOrder and OrderExpansion-composed
  ProcedureOrder fields, while filtering before pagination.
- Preserve native order identifiers and truthful request state: voided records
  are entered-in-error, discontinued intent is revoked, and only completed
  native Task evidence marks fulfillment complete.
- Ignore unavailable OrderType classes during subtype discovery so a retained
  type from an unloaded module cannot disable every ServiceRequest search.

## 2026-09-01

- Package the pinned HAPI FHIR R4 validation resources in the OMOD so native
  default profile validation has its complete runtime classpath.
