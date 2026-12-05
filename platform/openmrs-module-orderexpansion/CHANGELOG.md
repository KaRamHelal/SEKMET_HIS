# Changelog

## Unreleased

- Advanced to `1.0.1.0.13-SNAPSHOT` to consume FHIR2 `4.2.0.0.3-SNAPSHOT`
  (HIS-0028 D11); no orderexpansion behavior changes.

- Advanced to `1.0.1.0.12-SNAPSHOT` (HIS-0020-D-202): the module requires
  Initializer and its activator's `started()` applies fulfillment-policy
  defaults after Initializer's content load, `internal` to the Outpatient
  Consultation service and `internal,external` to every eligible orderable
  that has never had a policy row; start fails closed on an eligible
  orderable with no policy row or duplicate active policies. The
  `20260916-seed-o3-test-set` and `20260917-consultation` changesets mark ran
  when their content is absent (a cold database) instead of halting.

- Advanced to `1.0.1.0.11-SNAPSHOT` to consume FHIR2 `4.2.0.0.2-SNAPSHOT`;
  no orderexpansion behavior changes.

- Advanced the source-built OMOD to downstream revision
  `1.0.1.0.10-SNAPSHOT`: a queue service is billable when it is the Outpatient
  Consultation concept or a member of the consultation services concept set
  `2f4b9a7e-3c1d-4e58-9b6a-8d5c7e1a4f30`; `ensureIfBillable` creates nothing for
  other queues; `getActiveForPatient` returns every open Consultation
  ServiceRequest and skips ended queue entries; `/consultations/active` adds a
  `consultations` list and keeps `consultation` for the sole entry.
- Advanced the source-built OMOD to downstream revision
  `1.0.1.0.9-SNAPSHOT` after retaining the module-bound formatter's canonical
  byte form for the Consultation encounter source and focused test; no
  application behavior or dependency changed.
- Advanced the source-built OMOD to downstream revision
  `1.0.1.0.8-SNAPSHOT` and persist each Consultation ReferralOrder inside the
  native Order encounter required by OpenMRS, using the queue visit and
  location while retaining queue-entry idempotency.
- Advanced the source-built OMOD to downstream revision
  `1.0.1.0.7-SNAPSHOT` and aligned its FHIR2 API consumer with source-built
  `4.2.0.0.1-SNAPSHOT`, so the root reactor selects the local translator
  contract instead of the older published artifact.
- Advanced the source-built OMOD to downstream revision
  `1.0.1.0.6-SNAPSHOT` after carrying the module-bound formatter's exact
  tracked Java output required by the focused source-built test lifecycle; no
  application behavior or dependency changed.
- Advanced the source-built OMOD to downstream revision
  `1.0.1.0.5-SNAPSHOT` and moved the Consultation advisory lock from the
  privilege-enforced AdministrationService SQL API to the module's existing
  native Hibernate session, preserving the database lock without requiring
  ordinary clinical callers to hold `SQL Level Access`.
- Advanced the source-built OMOD to downstream revision
  `1.0.1.0.4-SNAPSHOT` and added one server-idempotent Consultation
  ReferralOrder per active Outpatient Consultation queue entry, using the
  native Queue, Order, OrderAttribute and FHIR ServiceRequest owners.
- Advanced the source-built OMOD to downstream revision
  `1.0.1.0.3-SNAPSHOT`, covered every direct concept exposed by the canonical
  O3 Tests Orderability set without overwriting configured policy, and made
  create-time Order attribute hydration replacement-idempotent while keeping
  persisted signed Orders immutable.
- Advanced the source-built OMOD to downstream revision
  `1.0.1.0.2-SNAPSHOT` and corrected the two fulfillment-policy SQL elements
  to the module's pinned Liquibase 2.0 XML schema while preserving the existing
  DBMS preconditions and changeset identities.
- Advanced the source-built OMOD to downstream revision
  `1.0.1.0.1-SNAPSHOT` and seeded the missing default policy for current native
  Test and active Drug orderables without overwriting configured policy.
- Added the native Concept policy and immutable Order attribute snapshot for
  signed internal/external service fulfillment, with strict OrderService
  validation and idempotent metadata/default-policy migration.
- Exposed Order attributes on native order create/read and a read-only
  attribute subresource; signed orders remain non-updatable and corrections
  use revision/discontinuation lineage.
- Composed the same canonical fulfillment extension into FHIR2 ServiceRequest
  and MedicationRequest output without adding another FHIR provider or route.
- Retired the zero-data duplicate performed-Procedure entity, DAO, service,
  ProcedureOrder collection and `/orderexpansionprocedure` REST writer after
  consumer migration to EMRAPI; historical tables and migrations remain
  preserved.
- Compose ProcedureOrder category and body site into the existing FHIR2
  ServiceRequest translation without adding another provider or route.
- Preserve ProcedureOrder request fields across copy and native revision while
  leaving performed Procedure facts attached only to their original request.
- Add focused copy/revision regression coverage for that request/performed-fact
  boundary.
- Added a Hibernate-managed monotonic `bigint` revision to
  `MedicalSupplyDispense` for the existing OpenMRS/Odoo CDC boundary.
- Exposed the read-only revision through the existing REST representations.
- Made REST delete and purge fail closed so missing clinical facts cannot be
  mistaken for inventory reversals.
- Added source tests for revision ownership and REST mutability boundaries.
- Declared the shared JUnit 4 dependency and parent-managed OpenMRS test POM so
  the API and OMOD tests, including context-sensitive validation, compile in
  the source-built platform reactor without changing packaged dependencies.
- Added the canonical order-scoped `MedicalSupplyDispense` REST search used by
  the owning O3 workflow, with native medication-dispense privileges.
- Made clinical lineage immutable on update; incomplete, mismatched, non-finite
  or over-order cumulative fulfillment is rejected before persistence.
- Aligned the module's REST Web Services compile contract with the assembled
  `3.5.0` module so native read-privilege enforcement is compiled and tested.
- Resolve the service-fulfillment validation fixture's patient, encounter and
  provider from the standard OpenMRS dataset so native validation receives
  persisted identities without changing production validation.
