# Hospital finance and inventory interoperability

## Purpose and ownership

SEKMET extends Ozone's OpenMRS/Odoo integration with stable patient, visit,
clinical-source, and fulfillment identities so clinical orders and dispenses
can be retried, revised, or discontinued without duplicating or corrupting
financial or warehouse records. The SEKMET hospital-finance addons and native
Odoo inventory models are the sole financial and stock authorities.

Legacy OpenMRS Billing and Stock Management modules are de-assembled from
runtime builds while retaining their source and historical database tables for
provenance. OpenMRS Core builds startup-order edges only between modules that
are actual startup candidates, so a loaded-but-stopped optional module cannot
deadlock a module such as Initializer that remains aware of it. Normal
required/aware ordering is unchanged when both modules are candidates, and this
does not activate either deprecated module, remove its source, or mutate its
persistent rows. On every initialization, the Initializer changelog also
reapplies deactivation of all `org.openmrs.module.stockmanagement.api.jobs.*`
scheduler rows so no legacy background job restarts.

| Concern | Owner | Responsibility |
|---|---|---|
| Clinical record and clinical mutation | OpenMRS | Patients, visits, encounters, orders, procedures, bed assignments, and fulfillment resources |
| Clinical-to-financial and clinical-to-stock propagation | `eip-odoo-openmrs` | Consume OpenMRS events, map canonical identity, and call bounded Odoo XML-RPC methods |
| Financial record and workflow | Odoo | Customers, quotations, charges, POS, invoices, credit notes, payments, deposits, claims, and receipts |
| Inventory record and workflow | Odoo | Products, warehouses, locations, lots, quantities, reservations, pickings, moves, valuation, procurement, and reports |
| Clinical financial and inventory display | Existing OpenMRS/O3 owners | Read narrow Odoo projections; never write or reserve financial or stock state |
| Synchronous O3 read boundary | OpenMRS FHIR Proxy and `fhir-odoo` | Authenticate, validate, and expose bounded FHIR reads backed by Odoo |
| Analytical projection | Debezium, Kafka Connect, and Flink | Observe committed OpenMRS/Odoo database changes without becoming an operational writer |

The machine-readable field and boundary contract is
[`contracts/hospital-finance.yaml`](../../contracts/hospital-finance.yaml),
paired with its route and model inventory in
[`contracts/hospital-finance-inventory.json`](../../contracts/hospital-finance-inventory.json).

## Active data flow

```mermaid
flowchart LR
  O3 -->|clinical write| OpenMRS
  OpenMRS -->|persistent CDC trigger plus canonical API hydration| EIP[eip-odoo-openmrs]
  EIP -->|bounded authenticated XML-RPC write| Odoo
  Odoo -->|read-only search_read| ERPOMOD[OpenMRS ERP OMOD]
  ERPOMOD -->|REST GET| BillingMFE[O3 billing-status MFE]
  O3 -->|authenticated FHIR POST search| FHIRProxy[OpenMRS FHIR Proxy]
  FHIRProxy -->|internal read| FHIROdoo[fhir-odoo]
  FHIROdoo -->|bounded authenticated XML-RPC read| Odoo
  OpenMRS --> Connect[Debezium and Kafka Connect]
  Odoo --> Connect
  Connect --> Flink
  Flink --> AnalyticsDB[(Analytics PostgreSQL)]
```

`eip-odoo-openmrs` communicates with Odoo through standard `/xmlrpc/2/common`
and `/xmlrpc/2/object` endpoints, invoking bounded ORM methods so native Odoo
constraints, record rules, and accounting/stock logic apply uniformly across
EIP calls and Odoo UI actions. SENAITE propagation is independent:
`eip-openmrs-senaite` owns laboratory copies and `eip-odoo-openmrs` owns
financial/stock copies.

Both the OpenMRS EIP watcher (`integration/openmrs-eip`) and the Odoo Java API
client (`integration/odoo-java-client`, upstream 3.3.5) are built from pinned
in-tree source in the same Maven reactor rather than remote snapshots. All
cross-application HTTP/XML-RPC/JSON-RPC calls enforce one transport policy:
10,000 ms connect timeout and 30,000 ms request/reply timeout. Odoo object
reads explicitly retain native `_classic_read` mode so many-to-one values keep
the standard `[id, display_name]` shape without secondary relation lookups.

## Signed clinical-request boundary

OpenMRS remains the signed order owner. The `ServiceRequest` and
`MedicationRequest` routes in `eip-odoo-openmrs` admit only hospital-fulfilled
orders and derive `cancel` solely from the route's explicit delete event
(hydrated cancelled/revoked updates remain upserts). When a discontinued order
arrives as an explicit `cancel` at its unchanged source version, Odoo cancels
its draft provisional charge (or marks it `reconciliation_required` once
dispensed) rather than treating the same-version digest difference as poison.
Direct-paid external work exits before any Odoo call.

Hospital-responsible requests invoke
`srx.clinical.request.srx_apply_clinical_request(payload)` in a single Odoo
ORM transaction:

- **Patient correlation:** The Patient CDC route is the sole `res.partner`
  writer; if a patient partner is not yet projected, the request is stored as
  `mapping_pending` without creating a partner.
- **Units of measure:** Service requests use the mapped product's native sale
  UOM; medication requests hydrate the native OpenMRS order via REST and map
  `quantityUnits.uuid` to the Initializer-owned `init.<concept UUID>` UOM
  identity. A `MedicationRequest` whose unit does not match the product's own
  UOM enters `mapping_pending` (`unit_not_product_unit`); units are never
  converted 1:1.
- **Company resolution:** With encounter-location mapping disabled,
  `base.main_company` must resolve to one positive company ID; when enabled,
  the encounter location UUID must resolve to one company. Every admitted
  request requires a real encounter, visit, and encounter location.
- **Order-type and orderable validation:** Each route JAR's
  `config/application.properties` owns its admitted `ServiceRequestRouter`
  order types (`eip.test.order.type.uuid` and siblings); Compose must not
  override them via environment variables. Because CIEL concepts use
  36-character hex-and-hyphen identifiers (such as `785AAAA…`), orderable
  validators across O3, `fhir-odoo`, `eip-odoo-openmrs`, and
  `srx_hospital_finance` accept 36-character hex/hyphen values verbatim, while
  resource, patient, visit, encounter, and location IDs require strict RFC 4122
  UUIDs.
- **Dispositions:** XML-RPC responses return exactly eight scalar fields:
  `status`, `resource_type`, `resource_uuid`, `source_version`, `digest`,
  `conflict_digest`, `state`, and `detail`. `mapping_pending` and `unpriced`
  are durable no-commercial-effect states; `poisoned` and
  `reconciliation_required` are durable Finance-owned manual dispositions
  resolved via the clinical-request form and `action_reconcile`.

## Clinical fulfillment propagation

`eip-odoo-openmrs` watches `medication_dispense` (OpenMRS Core) and
`medical_supply_dispense` (Order Expansion) through a single Debezium engine
(server ID `27001`, `snapshot.mode=schema_only`, offsets and schema history
persisted in `eip-home-odoo` at `/eip-home/.offsets.txt` and
`/eip-home/.history.txt`). Events land in `debezium_event_queue`, are polled
sequentially (up to 1,000 rows/second), and dispatch through
`direct:clinical-fulfillment-db-event` without a local error handler so
failures transfer durably to `sender_retry_queue` (retried sequentially every
30 seconds after a 30-second initial delay).

- **Monotonic versions and hydration:** Initializer upgrades
  `medication_dispense.date_created` and `date_changed` to `DATETIME(3)` so
  FHIR `meta.versionId` preserves millisecond precision. `MedicalSupplyDispense`
  exposes a read-only Hibernate `@Version` `bigint` `revision`. Both processors
  rehydrate current state from canonical OpenMRS FHIR/REST APIs using only the
  persistent CDC resource identity (never transient CDC row-state maps, which
  the retry table does not retain). `MedicationDispense` reads its unit concept
  UUID from the native OpenMRS REST record because FHIR2 emits mapped SNOMED or
  RxNorm unit codes. Physical deletion fails closed and is never fabricated
  into a return.
- **Canonical payload:** `stock.picking.srx_apply_clinical_fulfillment(payload)`
  accepts exact snake-case fields (`resource_type`, `resource_uuid`,
  `source_version`, `digest`, `patient_uuid`, `visit_uuid`,
  `request_resource_type`, `request_resource_uuid`, `location_uuid`,
  `quantity`, `uom_external_id`) with lossless decimal-string versions and
  lowercase SHA-256 digests. Completed/stopped dispenses map to recorded
  cumulative quantity; preparation, in-progress, on-hold, declined, cancelled,
  and entered-in-error map to desired zero.
- **Atomic Odoo stock execution:** Odoo advisory-locks the fulfillment
  resource, row-locks the correlated `sale.order.line`, resolves the dispensed
  item via `init.<OpenMRS drug or supply concept UUID>`, and applies only the
  resource's cumulative delta under the aggregate requested-quantity cap.
  Positive deltas reserve eligible lots by native FEFO and validate one
  outgoing picking linked to the sale line; storable drugs and supplies invoice
  native delivered quantity (net of linked returns). While a charge line has no
  stock moves, a substitution retargets the line and recomputes price/UOM; once
  moves exist, a second product on the same request is `blocked`
  (`mixed-product-dispense`). Negative deltas restore exact original lots and
  bins via `origin_returned_move_id`; post-invoice returns schedule an
  accounting review activity for a Finance Officer.
- **Dispositions and reports:** `applied`, `noop` (same version/digest), and
  `noop_older` acknowledge cleanly. Correctable conditions (insufficient stock,
  unit mismatch, unmapped dispensed item, over-dispense, mixed product) roll
  back stock effects, record `blocked` with a reason, and remain in
  `sender_retry_queue` until resolved. Same-version/different-digest conflicts,
  changed immutable lineage, or unmapped immutable locations/UOMs persist a
  terminal non-effectful `poisoned` event. Four native reports project over
  correlated lines and pickings: **Dispensing Logs**, **Prescribed Drugs**,
  **Fulfilled Prescriptions**, and **Non-Fulfilled Prescriptions**.

This architecture is one sequential consumer with durable backpressure;
altering batch sizes, concurrency, or consumer count requires a dedicated
architectural and capacity review.

## Bed occupancy commercial boundary

OpenMRS Bed Management owns `BedPatientAssignment`. `eip-odoo-openmrs` forwards
assignment intervals to the Claims-owned `srx.bed.occupancy` correlation model,
while native Odoo Sales and Accounting remain the commercial record:

- The first accepted interval freezes the mapped `BedType` service product,
  native Day UOM, patient pricelist, currency, daily rate, and visit coverage
  selection. Open intervals create no charge line; closed intervals bill exact
  elapsed UTC seconds divided by `86,400` on one `sale.order.line`.
- Before invoicing, interval updates adjust the provisional line, draft voids
  remove it, and confirmed-order voids set quantity to zero (using native
  unlock/write/relock when locked). After invoicing, changes enter
  `reconciliation_required`: positive deltas remain native `qty_to_invoice` for
  a supplemental invoice, while negative deltas or voids require an approved
  refund request and credit note. Physical delete is terminal poison.
- `srx.bed.occupancy.cutover_at` is set once when absent to clamp billable
  duration for pre-cutover active assignments without altering source times or
  historical accounting rows.

## Product catalogue propagation and query hygiene

Odoo owns the product catalogue, and `ProductSynchronizer` synchronizes drug
products into OpenMRS via `fhir-odoo`:

- **Batched external-ID resolution:** `fhir-odoo` resolves the configured drug
  category once, fetches products in a single `product.product.search_read`,
  and loads all product external identifiers in one `ir.model.data.search_read`
  (`res_id in (...)`) query, eliminating per-product N+1 RPC loops.
- **Medical supplies:** OpenMRS owns the seven members of its `Medical Supplies`
  concept set; `SupplyRequestRouter` places the concept UUID in
  `SupplyRequest.item`, and Odoo Initializer seeds matching stockable products
  in `product_variant/medical_supplies.csv` (verified by
  `tools/check-seed-data.py`).
- **Fail-closed Odoo Initializer:** `BaseLoader` batches `NO_UPDATE` and
  `EXTERNAL_TO_INTERNAL_ID` lookups via a single composite `(module, name)`
  query per file, `LanguageLoader` installs requested languages in one batch,
  and CSV imports fail closed on any returned `messages` entry (rolling back
  without writing checksums). Drug concept mappings are loaded from
  `zz_drug_concept_mappings_v2.csv` after `drugs.csv` and `lab_tests.csv`.
  Release-owned module reconciliation also inspects `--stop-after-init` logs
  and fails closed if Odoo logs `Failed to load registry` or
  `Failed to initialize database` with exit code zero.

## Canonical identities and location mapping

- `srx_openmrs_patient_uuid` uniquely identifies one Odoo `res.partner`;
  `srx_patient_identifier` holds the hospital identifier projection (no `ref`,
  `comment`, or `x_*` aliases, and no clinical weight or DOB copied into
  finance).
- `srx_openmrs_visit_uuid` uniquely identifies the retained `sale.order` for a
  visit; cancelling the last line retains the order for reactivation.
- `srx_source_resource_type` + `srx_source_resource_uuid` identify one clinical
  charge line; `srx_source_event_id` prevents duplicate application;
  `<resource-type>:<uuid>:<numeric-source-version>` identifies a fulfillment
  event.
- `stock.location.srx_openmrs_location_uuid` maps each active OpenMRS stock
  location UUID to exactly one internal Odoo stock location (`PHARM/Stock`,
  `WAREH/Stock`, and named ward stock locations) with FEFO enabled.
- Separate `ordering` rows map active OpenMRS login/prescribing locations to
  their serving `stock` location (initially Main Pharmacy) for order-hint
  queries. Clinical dispense consumption and stock role scopes resolve `stock`
  rows only, so an unmapped or ordering-only dispense location fails closed as
  `immutable-location-unmapped`.

## Native Odoo workflows and addons

### Role groups and operational workflows

Six flat SSO-aligned role groups (`Billing Cashier`, `Finance Officer`,
`Pharmacist`, `Storekeeper`, `Inventory Manager`, `Procurement Officer`)
inherit native Odoo Sales, POS, Accounting, Inventory, and Purchase rights,
intersected with location and operation-type record rules for stock mutations.

- **Discounts and refunds:** `srx.discount.request` applies approved percentage
  discounts on draft quotations/invoices; `srx.refund.request` creates a linked
  draft credit note after approval by a second Finance Officer and completes
  only after a reconciled payment. Direct unapproved discount edits or
  credit-note creation fail closed behind non-client-forgeable in-process
  sentinels.
- **Care-package allocation:** A care package is a saleable service product
  used solely as a price anchor on existing clinical `sale.order.line` rows;
  before confirmation/invoicing, the Finance validator ensures positive line
  subtotals sum to the frozen package total and rejects billing the anchor
  itself.
- **Completed-procedure doctor fees:** `eip-odoo-openmrs` forwards completed
  OpenMRS `Procedure` facts to `sale.order.line.srx_apply_doctor_fee(payload)`.
  Odoo resolves the provider partner, rule (`none`, fixed, or percentage of
  after-discount subtotal), expense account, and journal, and posts a standard
  general-journal `account.move` crediting the doctor's payable account.
  Missing configuration parks the row as `pending` for Finance Officer retry;
  performer changes or clinical voids reverse prior accruals via
  `_reverse_moves`. Customer invoices/refunds never re-rate an earned fee.
- **Stock requisitions:** `srx.stock.requisition` handles replenishment
  requests, dual-control Inventory Manager approval, and Storekeeper transfer
  execution via native internal `stock.picking`.

### Addon responsibilities

- **`srx_hospital_finance`:** Extends partners, sale orders/lines, invoices,
  payments, POS orders, deposits, discount/refund approvals, location scopes,
  requisitions, clinical fulfillment correlation/reports, and bounded order-hint
  methods.
- **`srx_hospital_claims`:** Owns payer plans, patient coverage, recorded
  eligibility, prior authorization, claims, appeals, and remittances. Claims
  validate active coverage, service-date intervals, eligibility, unexpired
  prior authorization, and per-coverage Gregorian-year `annual_limit` (using
  ordered plan/coverage row locks). Validated claims lock submitted lines and
  generate an internal FHIR `Claim` snapshot (`preAuthRef` included) with status
  `ready`; appeals generate a FHIR `CommunicationRequest`. Neither transmits
  externally.
- **`srx_l10n_eg_ereceipt`:** Prepares deterministic Egyptian Tax Authority
  (ETA) eReceipt JSON and SHA-256 digests (`prepared` state, downloadable) for
  paid POS orders. Outbound submission stays disabled unless explicitly enabled
  with `SRX_ETA_TRANSPORT_ENABLED=true`. Native `l10n_eg_edi_eta` remains the
  eInvoice and credit-note authority.

## Read-only clinical surfaces, O3 cashier desk, and synchronous FHIR boundary

### OpenMRS ERP facade and O3 cashier desk

The OpenMRS ERP module exposes two read-only endpoints consumed by O3
(`/ws/rest/v1/erp/patients/{patientUuid}/financial-summary` and
`/ws/rest/v1/erp/visits/{visitUuid}/financial-details`) backed by bounded Odoo
`search_read` calls.

For outpatient cashier workflows, O3 calls only the OpenMRS ERP facade, which
resolves the signed-in person's Odoo user (`OdooActor`, matched by email) and
delegates to `srx_hospital_finance` so Odoo's own groups, record rules, and POS
constraints enforce authorization. O3 never supplies prices or calls Odoo
directly.

| O3 action | ERP facade | Odoo owner and method |
|---|---|---|
| Collect cash per consultation | `POST /erp/outpatient-payments/collect-cash` | `srx.outpatient.payment.attempt` prepare, begin, finalize |
| Cash session on a free cash desk | `/erp/cashier/session[/open\|/close]` | `pos.session.srx_cashier_session_*` |
| Receipt of a collected consultation | `GET /erp/cashier/receipt` | `srx.outpatient.payment.attempt.srx_payment_receipt` |
| Discount request and decision | `/erp/cashier/discount-requests` | `srx.discount.request.srx_cashier_*` |
| Refund request and decision | `/erp/cashier/refund-requests` | `srx.refund.request.srx_cashier_*` (completion stays in Odoo) |
| Patient deposit | `/erp/cashier/deposits` | `srx.patient.deposit.srx_cashier_*` |

Each cashier operates in their own open `pos.session` on a free `pos.config`
(the release lifecycle opens the main desk for `hospital-admin`). Card/wallet
tenders, insurance copay collection, and O3 price editing remain excluded.

### Protected synchronous FHIR read boundary (`OpenMRS FHIR Proxy` -> `fhir-odoo`)

Order price hints, stock availability hints, and invoice status reads traverse
OpenMRS FHIR Proxy to the internal `fhir-odoo` servlet using form-encoded
`POST _search` only (legacy GET/read-by-ID shapes are rejected):

- **`ChargeItemDefinition/_search`** (`code`, `subject`, `location`): calls
  `product.product.srx_get_patient_order_price(...)` for a quantity-one,
  product-UOM, tax-exclusive pricelist quote.
- **`InventoryItem/_search`** (`code`, `location`): calls
  `product.product.srx_get_available_to_dispense(...)` for usable on-hand minus
  reservations across the mapped subtree (excluding expired, scrap, quarantine,
  and transit stock). Non-stockable items return a zero-total bundle with an
  explicit not-applicable outcome.
- **`Invoice/_search`** (`_id`, identifier, patient/subject, status, date;
  max page size 50): reads `out_invoice` and `out_refund` `account.move` rows
  and ACL-visible lines (omitting free-text line narratives) using an
  identifier-only patient subject.

Enforcement invariants:

- **Authorization and filter order:** Callers require `Get ChargeItemDefinition`,
  `Get InventoryItem`, or `Get Invoice`. `Hospital Administrator` holds all
  three; `Organizational: Doctor` and `Organizational: Pharmacist` hold price
  and availability only. OpenMRS Authentication declares awareness of FHIR
  Proxy so its Bearer filter runs first; FHIR Proxy requires Initializer so all
  three privileges are validated at startup. URL query parameters (such as O3's
  `_summary=data`) are stripped before forwarding the form body.
- **Admission, timeouts, and caching:** O3, FHIR Proxy, and `fhir-odoo` enforce
  4 concurrent requests, 60 req/min (burst 10), an 8 KiB body cap, 10,000 ms
  connect / 30,000 ms read timeouts, no retries, and
  `Cache-Control: private, no-store, max-age=0` / `Pragma: no-cache` on all
  responses (O3 caches price hints in memory for 5 minutes and availability for
  30 seconds without polling). Saturation returns non-PHI FHIR
  `OperationOutcome` with HTTP `429`/`503` and `Retry-After`.

## External boundary and security

- **No active external financial network transport:** Outbound payer,
  eligibility, prior-authorization, remittance, and ETA network transports are
  disabled by default. Connecting an external counterparty requires a separate
  integration contract, credentials, idempotency model, and audit boundary.
- **Service identity separation:** `base.user_admin` is the canonical Odoo
  service user for `eip-odoo-openmrs`, `fhir-odoo`, and the OpenMRS ERP reader,
  holding the hidden technical groups `SRX Clinical Fulfillment Integration` and
  `SRX Financial Read Facade`. No staff or SSO-projected user receives those
  groups, and `sekmet-50` (`hospital-admin`) never receives Odoo module or
  deployment administration rights.
- **Payment data minimization:** Only terminal-neutral card or wallet
  references may be stored; PAN, CVV, and other cardholder data are prohibited.
