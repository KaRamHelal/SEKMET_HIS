# Canonical EIP and persistent-data boundaries

Date: 2026-08-28  
Status: accepted for HIS-0011 implementation; extended for HIS-0018 RC3
Authority: Project maintainers, authorizations `HIS-0011-PCA-001` and
`HIS-0018-PCA-001`

## Original-to-current inventory

The imported upstream Ozone baselines are `eip-client` revision `e836c60` and
`eip-odoo-openmrs` revision `61e9f`; the SRX squash imports are `da0f84f0` and
`b222d30b` respectively. The shared client has no intended Java behavior fork;
SRX adds source/build provenance and pins its built artifact. The Odoo pair has
accepted SRX hospital-finance extensions, but seeding work also introduced
identity aliases and unrelated patient-domain writes that are not precedent.

| Area | Original Ozone shape | Current deviation | Decision |
|---|---|---|---|
| EIP CDC files | relative client defaults beneath ephemeral `/eip-client` | explicit `/eip-home/.offsets.txt` and `.history.txt` mounts | retain the mounts; they repair persistence required by the EIP contract |
| Patient identity | Odoo `res.partner.ref` | canonical UUID plus fallback to `ref`; hospital identifier also copied to `comment` and arbitrary configured fields | use only `srx_openmrs_patient_uuid` and `srx_patient_identifier` |
| Visit identity | Odoo `sale.order.client_order_ref` | canonical UUID plus fallback to `client_order_ref` | use only `srx_openmrs_visit_uuid` |
| Clinical charge identity | order and product matching | SRX source resource fields exist but product-only fallback remains | require `srx_source_resource_type` plus `srx_source_resource_uuid`; product is not clinical-event identity |
| Patient attributes | no SRX finance ownership | configurable weight, DOB and external-ID writes into arbitrary `x_*` partner fields | remove; those facts remain in their clinical owner unless separately authorized |
| Finance lifecycle | basic Odoo order creation | canonical patient/visit/encounter lineage, charge/fulfillment state, partial updates and cancelled-order reopening | retain as the accepted SRX finance boundary |
| EIP cold seed | no SRX Egyptian V2 gate | both offset files were required before the first source event | accept both offsets absent only for the proven empty pre-event state; established routes require both |

SENAITE retains the imported upstream baseline `52a701c2` and SRX import
`09ee5652`. Its accepted SRX changes are bounded reference parsing, concurrency
locks and verification; this decision authorizes no SENAITE schema mutation.

## Database and propagation analysis

No Liquibase changelog, SQL migration, Odoo migration, SENAITE upgrade step or
database reset is introduced by this restoration. The canonical Odoo fields
already exist in the installed `srx_hospital_finance` addon. HIS-0011 is
reconstructing empty application state, so no retained alias-only business rows
are silently translated. If retained rows are later found, execution stops and
a new authorization must define migration, rollback and verification.

OpenMRS remains the clinical writer. Debezium and the route-owned management
database carry source events; persistent offset/history files own CDC resume.
The Odoo EIP writes canonical lineage through XML-RPC. Odoo and its read-only
OpenMRS/O3 finance facade consume the result; Analytics consumes approved
projections. A line is correlated by source resource type and UUID so retry or
two requests for the same product cannot collapse into one business fact.

The persistent-store inventory, readers and migrators for OpenMRS, EIP state,
Odoo, SENAITE, identity/analytics, stream/cache state and default-off families
is normative in `contracts/ozone-protected-boundaries.yaml`.

## HIS-0018 clinical fulfillment extension

MedicationDispense and MedicalSupplyDispense remain OpenMRS-owned clinical
facts. Their warehouse effects extend the existing `eip-odoo-openmrs` pair and
enter Odoo only through
`stock.picking.srx_apply_clinical_fulfillment(payload)`. Native validated Odoo
pickings and moves remain the only stock and valuation writers. The pair must
preserve its source-built shared host, route-owned JAR, unique CDC consumer,
persistent offsets/history, management database, retry/poison state,
correlation, metrics and readback.

The canonical event identity is
`<resource-type>:<uuid>:<numeric-source-version>`. Same version and digest is a
no-op; an older version is a no-op; same version with a different digest is
terminal poison. Odoo resolves the exact product, UOM, approved UUID-mapped
location and company and chooses tracked lots by native FEFO. Quantity changes
produce auditable deltas and linked native returns; they never destructively
rewrite a prior move or guess a legacy lot.

Cutover is forward-only from a recorded watermark with Odoo as opening stock
truth. Historical OpenMRS Billing, Stock Management, MedicationDispense and
MedicalSupplyDispense rows are not replayed, migrated, backfilled or reconciled
into Odoo. Pending and retry work is drained or explicitly classified, never
discarded.

Order price and availability are synchronous reads, not EIP writes. The
authenticated OpenMRS FHIR Proxy delegates the exact POST search contracts to
internal `fhir-odoo`, which calls two bounded Odoo read methods. FHIR R4 Invoice
read/search is owned by that same facade over Odoo `account.move`. None of
these paths creates a browser-held Odoo credential, adapter alias, reservation,
stock movement or accounting mutation.

## Verification boundary

This implementation is intentionally committed without tests at the Director's
request. Before candidate acceptance, the protected-boundary contract check,
focused EIP unit tests, seed-boundary tests, VPS build, empty-state cold flow,
retry/idempotency flow and propagated browser/runtime evidence remain required.
