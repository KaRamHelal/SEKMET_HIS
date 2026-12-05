# Hospital finance and inventory operations

## Supported architecture and contracts

Odoo 17 is the single authority for hospital billing, accounting, claims,
e-receipt preparation, and stock inventory. The default `ODOO_ADDONS` assembly
includes three SEKMET addons operating as one internal hospital finance
capability:

- `srx_hospital_finance` (version `17.0.2.1.18`) — hospital tariffs, approvals,
  outpatient cashier desk, clinical fulfillment, visiting-doctor fees, stock
  requisitions, and clinical/warehouse reports
- `srx_hospital_claims` (version `17.0.1.3.0`) — coverage, eligibility, prior
  authorization, internal claims, adjudication, appeals, remittances, and bed
  occupancy charges
- `srx_l10n_eg_ereceipt` — deterministic Egyptian Tax Authority (ETA) e-receipt
  preparation and JSON payload export (external network transport disabled by
  default)

`eip-odoo-openmrs` owns asynchronous clinical-to-financial and fulfillment
propagation. Synchronous read-only financial lookups from OpenMRS O3 go through
the OpenMRS ERP read façade (`/ws/rest/v1/erp/...`) and OpenMRS FHIR Proxy to
internal `fhir-odoo`. Browsers never call Odoo directly.

Exact fields, states, location mappings, roles, and invariants are defined in
[`contracts/hospital-finance.yaml`](../../contracts/hospital-finance.yaml) and
[`contracts/hospital-finance-inventory.json`](../../contracts/hospital-finance-inventory.json),
verified statically by `python3 tools/check-hospital-finance-contract.py`.

## Legacy OpenMRS billing and stock module retirement

The deprecated OpenMRS Billing and Stock Management modules (`billing-omod`,
`stockmanagement-omod`, `@openmrs/esm-billing-app`, and
`@openmrs/esm-stock-management-app`) are not assembled in the current 35-OMOD /
46-O3-module distribution. On retained databases migrated from earlier
distributions:

- If either legacy OMOD was previously stopped (`billing.started=false` and
  `stockmanagement.started=false`), OpenMRS Initializer must still start
  cleanly; any module startup failure or dependency cycle triggers a fatal
  `module-startup-error` during OpenMRS readiness verification.
- The release Initializer changelog keeps legacy
  `org.openmrs.module.stockmanagement.api.jobs.*` schedulers disabled
  (`runAlways`).
- Preserved legacy database tables remain untouched for audit history; never
  migrate, backfill, delete, or reseed legacy OpenMRS billing/stock tables into
  Odoo.

## Build, upgrade, and runtime configuration

Run all builds and deployments through `deploy/srx-compose.sh` from the
deployment checkout root (see [Build, release and deployment](vps-build-release-deploy.md)):

1. Run `python3 tools/check-hospital-finance-contract.py` and the addon unit
   tests before releasing changes.
2. Run `sudo bash deploy/srx-compose.sh build` (or `build-check odoo` for a
   scoped image check). Never copy addon files into a running Odoo container.
3. When the backed-up Odoo reconciliation receipt changes, the lifecycle fences
   `eip-odoo-openmrs`, installs any new addons (`-i`), upgrades the complete
   enabled addon set (`-u`), renders mounted Initializer CSVs, and reads back
   `srx_hospital_finance` `17.0.2.1.18`, `srx_hospital_claims` `17.0.1.3.0`,
   the six `srx.stock.location.mapping` rows with FEFO, the EGP company setup,
   and all RPC entrypoints before restarting `eip-odoo-openmrs` and nginx.

### ETA transport switch

`SRX_ETA_TRANSPORT_ENABLED=false` is the default in `deploy/golden.env` and is
injected into the Odoo container. Values other than exact `true` or `false`
fail closed. While disabled, the ETA cron stays inactive and no external ETA or
payer network requests are made.

## Operator workflows

### Product catalogue synchronization

The scheduled Odoo-to-OpenMRS drug synchronizer reads the Medication bundle
from `fhir-odoo` within the 30-second request timeout using one product search
and one batched `ir.model.data` lookup. Initializer product and language
loaders similarly batch external-ID lookups and language installs and abort
fail-closed (without writing a checksum) if any import batch returns warnings
or errors.

Product concept mappings live in
`ozone/ozone/distro/configs/odoo/initializer_config/product_variant/zz_drug_concept_mappings_v2.csv`,
which sorts after `drugs.csv` and `lab_tests.csv`.

### Hospital tariff

One native Odoo pricelist, **Hospital tariff**
(`init.product_pricelist_hospital_tariff`, sequence `1`), prices all services:
consultations, procedures, laboratory tests, imaging, medical supplies, and
bed-day charges. **Discounted** and **Insured Patients** derive from it via
rules in `hospital_tariff/derived-pricelists.csv`, and the empty default Odoo
pricelist is archived. Service products keep list price `0` so an unpriced
service remains explicitly `unpriced`. Drugs keep their national-catalogue sale
price and are not listed in the service tariff. SENAITE hides prices
(`ShowPrices=False`).

- **Initial seeding:** `initializer_config/hospital_tariff/hospital-tariff.csv`
  seeds missing pricelist items (`fixed_price`, `percent_price`, and
  `price_surcharge` are `NO_UPDATE`), so subsequent releases never overwrite
  hospital-edited prices. `tools/check-seed-data.py` enforces that every
  orderable service and bed type has a positive tariff price.
- **Editing prices live:** Finance Officer, Financial Manager, and Hospital
  Administrator users open **Sales → Configuration → Pricelists → Hospital
  tariff** to update prices or derived rates immediately with no rebuild.
  Billing Cashiers cannot edit prices.
- **Bulk import:** use Odoo's native **Favorites → Import records** on
  pricelist items using the seed CSV columns.

### Clinical charge propagation and care packages

Clinical orders created or modified in O3 propagate via `eip-odoo-openmrs` to
one Odoo customer, visit quotation (`srx_openmrs_visit_uuid`), and canonical
order line (`srx_source_resource_uuid`). Never edit source identity fields
manually.

For **care packages**, a Billing Cashier or Finance Officer selects the
care-package service product on each participating clinical quotation line and
enters positive component amounts whose tax-exclusive, after-discount subtotals
equal the frozen package total before confirmation or invoicing. Do not add the
package product as an extra line. If the package tariff changes while the
quotation is draft, clear and reselect the package to snapshot the updated
price and reallocate.

### Visiting-doctor expense

A Finance Officer configures each visiting doctor's canonical OpenMRS Provider
UUID and fee rule (no-fee, fixed, or percentage) on the Odoo partner record,
and configures the company's expense account, general journal, and timezone.
When a completed OpenMRS Procedure arrives via EIP, Odoo posts the native
expense/payable entry, marks it `not_applicable`, or surfaces a `pending`
reason without blocking clinical care. After fixing configuration, use
**Retry Doctor Fee** on the pending line. An explicit clinical void reverses an
active accrual; a later patient refund does not automatically reverse an earned
doctor payable.

### Bed occupancy charges

OpenMRS Ward is the clinical command surface. `eip-odoo-openmrs` submits closed
intervals to `srx.bed.occupancy.srx_apply_bed_occupancy(payload)` and Odoo
exposes read-only rows under **Hospital Finance**:

- `open`: interval still active; no charge posted yet.
- `mapping_pending`, `coverage_pending`, `unpriced`: fix the patient/product
  mapping, visit, or tariff, then allow ordinary EIP replay.
- `reconciliation_required`: a native invoice already covers part of the line;
  invoice a remainder or submit/approve a refund request and post its credit
  note, then run **Reconcile Native Accounting**.
- `cancelled` / `reversed`: unbilled void (removed on draft or zeroed on
  confirmed orders) or billed void offset by approved credit notes.
- `poisoned`: terminal conflict or physical deletion evidence; preserve the row
  and reconcile at the clinical source rather than deleting rows or resetting
  offsets.

`srx.bed.occupancy.cutover_at` is set once automatically during Claims
initialization; never overwrite it manually.

### Clinical fulfillment propagation and blocked states

MedicationDispense (versioned by FHIR `meta.versionId`, with `datetime(3)`
precision) and MedicalSupplyDispense (versioned by `revision`) propagate via
`eip-odoo-openmrs` to `stock.picking.srx_apply_clinical_fulfillment(payload)`.
Odoo resolves the mapped stock location by UUID, selects lots via FEFO, and
validates native pickings. Same-version/same-digest replays and older versions
are no-ops; equal version with a different digest is terminal `poisoned`.
Post-invoice physical returns assign a manual credit-note activity to an active
Finance Officer.

Correctable conditions surface as `blocked` under **Inventory → Reporting →
Clinical Fulfillment Events** with one of five canonical reasons; the EIP
retries every 30 seconds until resolved:

| `blocked_reason` | Operator correction |
|---|---|
| `insufficient-stock` | Receive or transfer usable, unexpired stock into the dispensing location |
| `unit-not-product-unit` | Correct the dispense unit to the product's own unit in O3 Dispensing |
| `item-not-mapped` | Map the dispensed drug or supply to its Odoo product in the catalogue |
| `mixed-product-dispense` | Return the first product's dispense before dispensing a substitute on the same prescription |
| `exceeds-prescribed-quantity` | Reduce the dispense within prescribed quantity, or have the prescriber revise the order |

Never edit `stock.quant`, clear event rows, delete `debezium_event_queue` /
`sender_retry_queue` rows, or reset EIP offsets to force a fulfillment through.

### Order-entry FHIR reads

O3 queries order price (`POST /ws/fhir2/R4/ChargeItemDefinition/_search`),
availability (`POST /ws/fhir2/R4/InventoryItem/_search`), and invoices
(`POST /ws/fhir2/R4/Invoice/_search`) through OpenMRS FHIR Proxy to internal
`fhir-odoo` (`traefik.enable=false`, no public exposure). The proxy enforces
4 concurrent requests, 60 rpm (burst 10), 8 KiB max body, 10 s connect / 30 s
read timeouts, and dedicated `Get ChargeItemDefinition`, `Get InventoryItem`,
and `Get Invoice` privileges. A missing, rate-limited (`429`), or unavailable
(`503`) upstream renders as unavailable in O3 — never as `0` — and never blocks
clinical ordering.

### O3 cashier desk

- **Roles:** cashiers hold the **Billing Cashier** (Odoo) and **Cashier Desk**
  (OpenMRS `Organizational: Billing Cashier`) collections; registration clerks
  collecting cash hold **Registration Clerk** and **Billing Cashier**.
- **Cash sessions:** on the Cashier desk dashboard, each cashier opens their
  own session on a free desk with opening cash and closes it with counted cash
  (one open session per `pos.config`; three desks are seeded by default, and
  additional desks can be added in Odoo Point of Sale).
- **Collection, requests, and deposits:** **Collect cash** posts exact billed
  price and prints the POS receipt; **Request discount** (unpaid consultation)
  and **Request refund** (posted invoice) route to Finance Officer or General
  Manager approval (no self-approval); **Record deposit** posts a native
  customer cash payment tracked on the patient chart.

### Role separation, approvals, and reports

Assign **Billing Cashier**, **Finance Officer**, **Pharmacist**, **Storekeeper**,
**Inventory Manager**, and **Procurement Officer** separately. Mutation access
is scoped by assigned locations and operation types; technical integration
groups (`SRX Clinical Fulfillment Integration`, `SRX Financial Read Facade`)
belong exclusively to `base.user_admin` and must never be assigned to staff.

- **Discounts & refunds:** use **Hospital Finance → Discount Requests** and
  **Hospital Finance → Refund Requests**. Requesters cannot self-approve.
  Approving a refund creates a draft credit note that a Finance Officer posts
  and reconciles with an outbound payment before completing the request.
- **Ward/pharmacy replenishment:** use **Inventory → Operations → Stock
  Requisitions** (approved by a separate Inventory Manager and fulfilled via a
  native Storekeeper transfer).
- **Clinical reports:** **Inventory → Reporting → Clinical Reports** provides
  Dispensing Logs, Prescribed Drugs, Fulfilled Prescriptions, and Non-Fulfilled
  Prescriptions.
- **Warehouse reports:** **Inventory → Reporting → Warehouse Reports** provides
  ten location-scoped read-only outcomes (plus native **Moves History** for
  bin/stock cards and **Inventory Valuation**):

| Report | Authoritative Odoo source |
|---|---|
| Stock Status | Internal `stock.quant` rows (on-hand, reserved, available by product, location, lot) |
| Stock Consumption | Done `stock.move.line` rows from internal to non-internal locations (product/month pivot) |
| Stock Receipt | Done move lines from non-internal to internal locations (destination/month) |
| Stock Issue | Done move lines on outgoing operations (source/month) |
| Stock Forecast | Storable `product.product` rows (on-hand, free, incoming, outgoing, forecasted) |
| Stock Expiry and Expiry Forecast | Positive internal lot quants with expiration dates and Expired/Upcoming filters |
| Stock-Out | Per-location reorder rules with positive quantity to order |
| Stock Transfer Out / In | Done internal-to-internal move lines (source/month and destination/month) |
| Most/Least Moving Items | Done internal-to-non-internal move lines in product pivot with Most/Least Moving favorites |

### Internal claims and prepared ETA receipts

1. Create a payer partner (marked as payer), plan, and active patient coverage
   (payer + patient shares must sum to 100%).
2. Record eligibility and prior authorization when required by the plan.
3. Create the claim, add lines, validate (computing line copays and reserving
   any positive Gregorian annual limit under row lock), and choose **Finalize
   Internally** (`ready` stores the FHIR Claim without transmitting externally).
4. Record manual adjudication, appeals, and remittances natively. Cancel an
   erroneous unpaid claim rather than editing submitted identity facts.
5. Paid POS orders automatically prepare one receipt under **Hospital Finance →
   ETA eReceipt Drafts**; use **Download JSON** for internal copies.

## Verification and troubleshooting

After deployment, verify installed addon versions (`17.0.2.1.18` / `17.0.1.3.0`),
`SRX_ETA_TRANSPORT_ENABLED=false` with inactive ETA cron, zero external payer
or ETA network traffic, clean OpenMRS-to-Odoo order and fulfillment
propagation, and `sekmet-50` browser journeys in Chrome DevTools.

| Symptom | Resolution |
|---|---|
| Cashier desk reports all desks in use | Close a finished session on the desk, or add another `pos.config` in Odoo Point of Sale; never close another cashier's session from O3 |
| `Collect cash` returns `pos_session_required` | Open the cashier's own session on the Cashier desk dashboard |
| Cashier call reports user does not map to one active Odoo user | Have the user sign into Odoo once (creates their SSO user) and confirm OpenMRS and Keycloak emails match |
| New addon fields or views are missing | Rerun `build` or `deploy-release` so the full-addon upgrade gate executes; never patch individual modules manually |
| ETA records retry or attempt outbound calls | Confirm `SRX_ETA_TRANSPORT_ENABLED=false` and that the ETA cron is inactive |
| O3 billing widget fails while Odoo works | Inspect OpenMRS `/ws/rest/v1/erp/` logs and `base.user_admin` XML-RPC credentials; never expose Odoo directly to browsers |
| Clinical fulfillment or doctor fee is `pending` / `blocked` / `poisoned` | Resolve the named config or stock issue and let EIP retry (or click **Retry Doctor Fee**); preserve `poisoned` rows for clinical/source reconciliation without clearing queues or offsets |
