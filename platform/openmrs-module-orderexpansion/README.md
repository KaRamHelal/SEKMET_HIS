# OpenMRS Order Expansion

This in-tree OpenMRS module owns the additional Procedure Order and Medical
Supply Order types used by SEKMET. It also owns the clinical
`MedicalSupplyDispense` fact and its existing authenticated REST resource at
`/ws/rest/v1/medicalsupplydispense/{uuid}`.

## Procedure order revision contract

`ProcedureOrder` remains the native requested-procedure subtype. Its specimen
type, body site, category and related-request reference survive normal copies
and native OrderService revisions. Each revision receives independent active
OrderAttribute records through the core Order owner; attribute IDs, UUIDs and
owners are never reused. Performed facts belong only to EMRAPI Procedure; this
module exposes no competing performed-result entity, service or REST resource.
The retired `procedures` and `encounter_procedures` tables remain preserved as
zero-row historical schema and are not writing surfaces.

Release metadata creates the native Procedure Order under stable UUID
`4237a01f-29c5-4167-9d8e-96d6e590aa33` through the existing Ozone Initializer
`ordertypes/clinical-orders.csv` owner. Core Referral Order metadata is defined
beside it under OpenMRS' canonical UUID. The module does not create either
OrderType during activation or maintain a second metadata path.

The same Initializer owner defines `Imaging Order` under stable UUID
`80a9242f-bf45-4f7d-9654-8b7fd7412532`. It uses this existing ProcedureOrder
Java class with the native `Radiology/Imaging Procedure` ConceptClass and no
parent OrderType. The smallest default catalogue is the canonical generic
`X-ray imaging` concept in the `Imaging orderables` ConvSet; hospitals extend
that native set through metadata rather than another catalogue service. The
existing O3 general-order basket posts and preserves REST type
`procedureorder`. Arabic UI presentation stays in the existing O3 native
catalogue; clinical concept terminology remains canonical English. Worklist
admission remains the separate
`eip-openmrs-orthanc` responsibility.

FHIR2 remains the single ServiceRequest owner. This module contributes only
ProcedureOrder category and body site through FHIR2's public translator
composition; it does not expose another FHIR provider or request route.

## Outpatient Consultation request identity

The active `Outpatient Consultation` QueueEntry owns exactly one native
`ReferralOrder`, projected by the existing FHIR2 owner as a ServiceRequest.
The `consultationContext` Order attribute stores only the queue-entry UUID.
The authenticated check-in user remains the requester/orderer; the queue's
service Concept is the orderable and its Location supplies internal service
fulfillment. The bounded ensure endpoint is idempotent under a database-scoped
lock and rejects inactive visits, non-consultation queues, missing provider
identity and conflicting duplicates. It never creates a payment or writes
Odoo. The lock runs through the module's injected native Hibernate session;
it must not call `AdministrationService.executeSQL`, because doing so would
incorrectly require the clinical caller to hold technical `SQL Level Access`.

## Signed service fulfillment contract

The orderable Concept owns its admitted destinations through the native
`allowedFulfillmentDestinations` Concept attribute. A new or revised Order
owns one immutable signed snapshot through the native
`fulfillmentDestination`, `operatingOrganization`, `serviceLocation`,
`billingResponsibility` and optional `specimenCollectionLocation` Order
attributes. The module migration creates those stable native attribute types.
Default policies follow content, which Initializer loads after every module's
Liquibase: the module requires Initializer, and its activator's `started()`
gives the Outpatient Consultation service `internal` and every other eligible
orderable (a class mapped by an order type, a native Test, an active drug's
concept or a direct member of the O3 Tests Orderability set)
`internal,external`, only where the concept has never had a policy row. It
never classifies historical orders or overwrites or re-adds an
administrator-owned policy, and startup fails closed while an eligible
orderable has no policy row or duplicate active policies (HIS-0020-D-202).

Canonical values are deliberately finite: `internal`, `external` or
`internal,external` for policy; `internal` or `external` for destination; a
positive decimal Odoo `res.partner` ID for an external performer;
`on-site:<OpenMRS Location UUID>` or `off-site:<description>` for service
location; and `hospital` or `patient-pays-provider` for billing. Non-canonical,
duplicate, incomplete or contradictory selections fail native OrderService
validation. Existing pre-R2 orders without a snapshot remain readable and can
be stopped; a revision is a new Order and must carry a valid current selection.

The existing `/ws/rest/v1/order` owner accepts embedded attributes only while
creating the signed Order and returns active attributes on read. Its attribute
subresource is read-only, and the parent Order remains non-updatable; correction
uses native REVISE or DISCONTINUE lineage. FHIR2 remains the sole FHIR provider.
Create-time collection hydration replaces only transient attributes already
attached to that unsaved Order, so repeated REST conversion cannot duplicate a
signed value; persisted attributes are never rewritten through this property.
OrderExpansion contributes the same
`https://sekmet-his.org/fhir/StructureDefinition/service-fulfillment`
output extension to ServiceRequest and MedicationRequest. MedicationRequest
input containing that output-only extension fails closed instead of silently
discarding the signed selection.

## RC3 medical-supply fulfillment contract

OpenMRS remains the clinical owner; this module does not own products, stock,
lots, valuation or warehouse movements. `MedicalSupplyDispense` records
patient consumption against one Medical Supply Order. Multiple dispense UUIDs
may represent independent cumulative partials under the same order.

The entity carries a Hibernate-managed, monotonic `revision` persisted as a
database `bigint`. The revision is returned in every REST representation but
is not client-writable. Create and semantic update remain supported. REST
delete and purge fail closed, because disappearance cannot be interpreted as a
physical return.

The authenticated REST owner supports one bounded search parameter,
`medicalSupplyOrder`, so the owning O3 medical-supply surface can list and
correct the facts for exactly one order. Unbounded listing is unsupported.
Reads require the native `Get Medication Dispense` privilege; creates and
updates require `Edit Medication Dispense`. A semantic update may change only
quantity, status, status reason and dispense date. Patient, encounter, order,
concept, unit, location and dispenser lineage are immutable after creation.

The service rejects incomplete or cross-order references, negative or
non-finite quantities and a cumulative effect above the source order quantity.
Reducing an existing versioned fact is the supported correction/return input;
physical deletion remains unsupported.

The existing `eip-odoo-openmrs` application pair watches the
`medical_supply_dispense` table, captures the committed UUID/revision, hydrates
this REST resource and applies the desired fulfillment state through Odoo's
one bounded stock method. This module never calls Odoo and never writes the
deprecated OpenMRS Stock Management ledger.

## Source and assembly identity

- Upstream base: `1.0.1-SNAPSHOT`
- Maven parent: `org.openmrs.module:orderexpansion:1.0.1.0.13-SNAPSHOT`
  (`.0.11` is the eleventh SEKMET downstream numeric revision)
- API artifact: `org.openmrs.module:orderexpansion-api`
- OMOD artifact: `org.openmrs.module:orderexpansion-omod`
- OpenMRS module ID: `orderexpansion`
- Java package: `org.openmrs.module.orderexpansion`
- REST Web Services compile contract: `3.5.0`, matching the assembled Ozone
  distro rather than an older independently resolved module API

The module is built from this repository through the platform reactor and the
isolated distro Maven repository, then consumed by the Ozone distro and exact
component lock. Do not upload a separately built OMOD or substitute a
published package.

All Maven/package/runtime verification is VPS-only and follows
`docs/architecture/srx-openmrs-module-standard.md` and
`docs/operations/vps-build-release-deploy.md`. A source compile or present OMOD
does not prove schema migration, module startup, REST revision readback or EIP
convergence.

The API's context-sensitive validation test consumes the parent-managed
OpenMRS test POM at test scope. That dependency is build-only and does not add
OpenMRS, Spring or test libraries to the packaged module runtime.
