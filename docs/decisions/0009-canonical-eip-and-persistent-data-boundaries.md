# Canonical EIP and persistent-data boundaries

Status: accepted.

## Canonical integration shape

SEKMET HIS builds `eip-client`, `eip-odoo-openmrs`, `eip-openmrs-senaite`, and
`eip-openmrs-orthanc` from pinned in-tree source rooted in upstream Ozone HIS.
`eip-client` carries no custom Java behavior fork; SEKMET adds build provenance
and pins the resulting artifact. `eip-odoo-openmrs` extends the upstream pair
with canonical hospital-finance and clinical-fulfillment lineage while rejecting
ad-hoc identity aliases and non-financial clinical writes.

| Area | Upstream Ozone shape | Canonical SEKMET boundary |
|---|---|---|
| EIP CDC files | Relative client defaults beneath ephemeral `/eip-client` | Explicit persistent `/eip-home/.offsets.txt` and `.history.txt` mounts |
| Patient identity | Odoo `res.partner.ref` | Canonical `srx_openmrs_patient_uuid` and `srx_patient_identifier` (no `ref` or `comment` fallback aliases) |
| Visit identity | Odoo `sale.order.client_order_ref` | Canonical `srx_openmrs_visit_uuid` (no `client_order_ref` fallback alias) |
| Clinical charge identity | Order and product matching | Canonical `srx_source_resource_type` plus `srx_source_resource_uuid` (product is never clinical-event identity) |
| Patient clinical attributes | None | Weight, DOB, and unrelated clinical demographics remain in OpenMRS and are never copied to arbitrary Odoo `x_*` partner fields |
| Finance lifecycle | Basic Odoo quotation creation | Canonical patient/visit/encounter lineage, charge/fulfillment state, partial updates, and cancelled-order reopening |
| EIP cold start | Offsets initialized on first event | Absent offset files are permitted only in a proven empty pre-event state; established routes require both persistent files |

SENAITE retains its upstream schema with bounded SEKMET reference parsing,
concurrency locks, and verification; no custom SENAITE schema mutation is
authorized.

## Database and propagation ownership

OpenMRS remains the clinical writer. Debezium and each route-owned management
database carry source events, while persistent offset and history files own CDC
resume state. The Odoo EIP writes canonical lineage through Odoo's authenticated
XML-RPC API. Odoo and the read-only OpenMRS/O3 finance facade consume the
result, and Analytics consumes approved projections. Every charge line is
correlated by source resource type and UUID so retries or multiple requests for
the same product cannot collapse into one record.

The normative inventory of persistent stores, writers, readers, and migrators
across OpenMRS, EIP state, Odoo, SENAITE, Orthanc, Keycloak, Analytics, and
caches is maintained in `contracts/ozone-protected-boundaries.yaml`.

## Clinical fulfillment and synchronous read boundaries

`MedicationDispense` and `MedicalSupplyDispense` remain OpenMRS-owned clinical
facts. Their warehouse effects extend `eip-odoo-openmrs` and enter Odoo only
through `stock.picking.srx_apply_clinical_fulfillment(payload)`. Native
validated Odoo pickings and moves remain the sole stock and valuation writers.
The pair preserves its source-built shared host, route-owned JAR, unique CDC
consumer, persistent offsets/history, management database, retry/poison state,
correlation, metrics, and readback.

The canonical fulfillment event identity is
`<resource-type>:<uuid>:<numeric-source-version>`:

- Same version and digest is an idempotent no-op.
- An older version is an idempotent no-op.
- Same version with a different digest is recorded as terminal poison.

Odoo resolves the exact product, unit of measure, approved UUID-mapped location,
and company, selecting tracked lots by native FEFO. Quantity corrections produce
auditable deltas and linked native returns rather than destructively rewriting
prior stock moves. Inventory cutover is forward-only from a recorded watermark
with Odoo as opening stock truth; historical OpenMRS Billing and Stock rows are
not replayed or backfilled. Pending and retry queues are drained or explicitly
classified, never silently discarded.

Order price, availability, payment status, and FHIR R4 `Invoice` read/search are
synchronous reads, not EIP writes. The authenticated OpenMRS FHIR Proxy
delegates those exact contracts to internal `fhir-odoo`, which invokes bounded
read-only Odoo service methods over `product.product` and `account.move`. None
of these read paths creates a browser-held Odoo credential, adapter alias, stock
reservation, stock movement, or accounting mutation.

## Verification boundary

Release verification requires the protected-boundary static contract check
(`tools/check-protected-boundaries.py`), focused EIP unit tests, source-built
assembly, empty-state cold flow, retry/idempotency checks, and propagated
runtime/browser verification.
