# Hospital finance and inventory operations

## Supported shape

The default Odoo addon list includes `srx_hospital_finance`,
`srx_hospital_claims` and `srx_l10n_eg_ereceipt`. They are one internal hospital
finance capability. The OpenMRS/Odoo EIP remains active; payer and ETA network
transports remain inactive.

HIS-0018 closed after its exact release proved the Odoo-owned replacement,
including all 32 native outcomes and the three boundaries. The current
accepted application baseline is Golden v4; the 37/48 predecessor and 35/46
cutover below are historical RC3 evidence, not current build or rollback
instructions. Use the [active release runbook](vps-build-release-deploy.md)
and current project context for a new
candidate. HIS-0020 owns the status and exact-release proof of subsequent
hospital finance slices.

Exact fields, states and endpoints are defined by
[`contracts/hospital-finance.yaml`](../../contracts/hospital-finance.yaml).
Route and model inventories are in
[`contracts/hospital-finance-inventory.json`](../../contracts/hospital-finance-inventory.json);
add a new route there, never by widening the protected contract.

## Historical RC3 activation gate

This section records the completed HIS-0018 cutover. Do not select either
module-count label as a current release target; current assembly is determined
by the component lock and exact release manifest.

The retained corrected predecessor had exact 37 OMODs and 48 O3 modules and
contained the approved Odoo, EIP, role, report and order-hint behavior. D27
superseded the earlier C8-before-C9 source order. The subsequent 35/46 RC3
release and its 32-outcome, 14-report and negative legacy proof are recorded
in the implemented HIS-0018 progress.

The predecessor keeps the two deprecated OMOD files assembled but sets
`billing.started=false` and `stockmanagement.started=false`. Initializer must
still start and execute its release-owned configuration. The OpenMRS readiness
gate must fail with `module-startup-error` if the current container logs a
dependency cycle or module start failure; a healthy container and matching 37
OMOD files are not sufficient. Confirm the exact MedicationDispense precision
changeset exists in `liquibasechangelog` and both audit columns read back as
`datetime(3)` before recording the forward watermark.

The de-assembled candidate is exact 35 OMODs and 46 O3 modules and differs only
by removal of OpenMRS Billing 2.3.0, OpenMRS Stock Management 3.0.0,
`@openmrs/esm-billing-app`, `@openmrs/esm-stock-management-app` and consequent
lock/provenance bytes. Its versioned Initializer changelog disables every
retained `org.openmrs.module.stockmanagement.api.jobs.*` scheduler after
de-assembly. This second change is `runAlways`: the predecessor's final Stock
Management module upgrade or a deliberate compatible-predecessor switch can
run after the earlier stop and restore its async job. Final-release activation
therefore reapplies the stop before the D20 readback. Scheduler configuration
is lifecycle state, not one of the preserved legacy domain tables. Never
remove legacy source, tests, locks, tables or rows. Never migrate, backfill,
reconcile, delete, reset or reseed them.

For this cutover, the active predecessor's 42 legacy-table count fingerprint is
`f65aa98b86c1b29b5ca0b7ad090f50944c032d2e35e1a231e5ea90db309fc568`.
The exact same counts and fingerprint are required after final activation and
after rollback/reactivation.

## Build and deployment

All commands run on the VPS from `/opt/srx-his`. Do not build or run Odoo
locally.

1. Confirm the worktree is clean and the intended source revision is present.
2. Run the documentation/contract checks and the three addon test tags through
   the Odoo image's native test runner.
3. Build through `bash deploy/srx-compose.sh build-check odoo` or the complete
   release command required by the active golden checkpoint.
4. Run the normal release-forming `bash deploy/srx-compose.sh build`. It forms
   and activates one complete candidate. When the exact backed-up Odoo input
   receipt differs or is absent, it fences the EIP, upgrades the complete
   effective addon set as one dependency-closed retained-state gate and
   recreates Odoo. Every lifecycle still performs the combined native readbacks
   and restarts the proxy before it may report `ready`. Do not copy addon files
   into a running container.

An image rebuild changes available source; it does not upgrade an already
installed Odoo module. The upgrade is a versioned schema/data migration and is
not seed data. Do not repeat seeding on every deployment.

The wrapper-owned retained-database gate compares the effective Odoo input with
its exact backed-up receipt. On mismatch or absence it fences the old EIP,
stops Odoo, upgrades the complete effective enabled addon set in one
dependency-closed invocation and starts the new process. An exact receipt skips
the stop and `-u`, but the combined native readbacks and proxy restart remain
mandatory. This is lifecycle-internal and has no operator reconstruction
recipe. Do not run an addon upgrade, service restart or proxy restart as a
release step: `build` and `deploy-release` own the exact ordering so source,
installed module versions, migrations and Initializer state cannot diverge.

For this source, the upgrade must report `srx_hospital_finance` version
`17.0.2.1.11`. The subsequent Initializer pass must reactivate the native `WH`
warehouse, load exactly six `srx.stock.location.mapping` rows, resolve their
exact complete names and assign FEFO. It must not delete, move or repurpose a
retained loose Pharmacy location; that superseded seed is simply absent from
future initialization.

## Migration behavior

The internal-only transition performs these idempotent retained-state changes:

- rename the Claims finalization timestamp column;
- migrate Claim and Appeal `submitted` states to `ready`;
- migrate unsent ETA `pending`/`retry` states to `prepared`;
- mark queued claim, appeal and ETA delivery events `disabled` without deleting
  their payload or audit information;
- deactivate the ETA cron even when its XML record was previously loaded under
  `noupdate`.

Historical ETA `submitted`, `valid`, `invalid` and `cancelled` records are not
rewritten.

## Runtime configuration

`SRX_ETA_TRANSPORT_ENABLED=false` is mandatory in the golden environment and is
passed to the Odoo container by the Compose overlay. Missing values default to
false; values other than exact `true` or `false` fail closed. Golden operation
must not define ETA credentials or endpoints.

HIS-0010 will own any future transport activation. Setting the switch alone is
not an accepted activation procedure.

## Operator workflows

### Product catalogue synchronization

The scheduled Odoo-to-OpenMRS drug synchronizer must obtain the complete Odoo
Medication bundle within the canonical 30-second request limit. Do not raise
that limit to hide a slow catalogue read. The facade must perform one product
search and one batched external-ID search for the returned product IDs; a
per-product `ir.model.data` lookup is a failed image. The exact corrected-image
proof records catalogue size, bundle count and duration without printing drug
names or identifiers.

After the bundle is returned, the existing synchronizer deliberately handles
each drug as one OpenMRS existence/retirement check plus its FHIR update. Do
not convert those writes to a bulk request or add a queue: that would change
the existing partial-failure and update semantics. Investigate any suspected
N+1 by inventorying the entire result-set loop and its downstream calls; fix
repeated row hydration at its owning query rather than tuning timeouts.

Before accepting B01/S01, read back every Odoo drug-category product and
require exactly one external identity plus the configured canonical concept
source/code where synchronization requires it. The `d96a94d` predecessor had
354 uniquely identified drug products but zero populated concept mappings.
Its two-row mapping CSV was already checksum-marked as processed, so neither a
manual field edit nor deleting the checksum is acceptable. Release convergence
must consume the single versioned
`product_variant/zz_drug_concept_mappings_v2.csv` input. It sorts after the
product source files and retains exactly the two authorized mappings; the old
filename must be absent rather than kept as an alias.

Initializer product preprocessing must also use one parameterized
module-qualified external-ID query for all field-rule rows in a file. One
`ir_model_data` query per product row, or a lookup by external-ID name without
its module, is a failed image. The current 354-product catalogue would
otherwise add 354 reads through `NO_UPDATE`. When this or another N+1 is
suspected, inventory the complete owning loop and its downstream calls and fix
the multiplicative access in code; do not compensate with a larger timeout,
poll change or cache setting.

The language initializer follows the same rule. It must resolve every unique
requested language code with one inactive-language search and invoke one
native multi-language installation wizard. A search or wizard per XML element
is an N+1 and is not accepted merely because the current file has two rows.

Initializer success requires a structured import result with an empty
`messages` list and an `ids` list for every batch. Any error, warning,
malformed result, missing model or empty mapped batch aborts initialization
before the checksum write. Logs may report only the model and aggregate
message counts, not rows or import message bodies. `build` or `deploy-release`
owns that fail-closed pass; do not invoke the loader, delete a checksum or edit
a mapping manually. After the exact release is ready, read back the two Odoo
mappings, require the complete Medication bundle within 30 seconds and confirm
the existing synchronizer converges them into OpenMRS.

The release-owned Odoo module reconciliation command captures its one-shot
output in a private transient file while streaming the same output to the
release log. A non-zero process result is preserved, and either fatal registry
or database-initialization marker also forces a non-zero result when Odoo exits
zero. The temporary copy is then removed. Before any lifecycle registry shell
loads Odoo, the wrapper applies the same environment substitution to mounted
Initializer CSVs as the pinned Odoo image entrypoint. This remains necessary
when an exact reconciliation receipt skips `-u`, because every release has a
fresh unrendered runtime distro and Initializer checksums the bytes it reads.
Registry startup is still the sole Initializer invocation; do not call its
activator again. After a successful upgrade, one Odoo registry shell performs
all four native retained-state readbacks and only then writes the exact input
fingerprint to `/mnt/checksums`; that volume is already part of the same
backup/restore set as Odoo state. An exact receipt skips `-u` on later release
replays but never skips rendering or those readbacks. Do not accept the shell
exit status or receipt alone as upgrade evidence; `build` or `deploy-release`
must pass `odoo-module-reconciliation` and `odoo-state-readback` before
starting the candidate EIP.

### Hospital tariff (HIS-0020 D238)

One native Odoo pricelist, **Hospital tariff**
(`init.product_pricelist_hospital_tariff`, sequence 1), prices every service:
consultations, procedures (emergency, hemodialysis), laboratory tests,
imaging, medical supplies, and the bed-day price of each bed type. It is the
patients' default pricelist. **Discounted** and **Insured Patients** derive
from it through stable-ID rules in `hospital_tariff/derived-pricelists.csv`,
each with an All Products rule, so no service falls back to a product's own
list price. The empty Odoo default pricelist is archived.
`setting/hospital_tariff_convergence.xml` converges a database seeded before
D238 once: it zeroes the services' list prices and removes rules without a
stable ID. Drugs keep their
national-catalogue sale price and are not in the tariff.

SENAITE presents no prices: the `senaite.monkeypatches` profile (version
1002) turns its native `ShowPrices` setting off, and the release SENAITE
profile reconciler fails while prices are still shown.

Everything O3 offers for ordering is priced (D238 amendment 4).

- Each O3 order type offers a bounded orderable set:
  - procedures: *Procedure orderables*, the hospital's procedure list,
    `b7d4e2a9-3c61-4f8e-9a52-6e1d0c7f4b38`;
  - imaging: *Imaging orderables*;
  - referrals: *Referral orderables*;
  - lab tests: the base *Tests Orderability* set.
- Every member has a service product and one tariff price.
- `tools/check-seed-data.py` fails on an open menu or an unpriced member.
- To offer a new procedure, add it to the procedure set, its service product
  and its tariff row together.

Service products carry a list price of 0. A service with no tariff item
therefore stays `unpriced` instead of charging a stale list price.

- **Seeding.** The release seeds the tariff from
  `initializer_config/hospital_tariff/hospital-tariff.csv` through the
  initializer's `product.pricelist.item` loader, with
  `fixed_price`, `percent_price` and `price_surcharge` set to `NO_UPDATE`. A
  seed creates missing items only and never changes an existing price or rate. `tools/check-seed-data.py` fails the build if any
  service product or bed type lacks exactly one positive tariff price.
  Each item prices its service's product template (`applied_on` Product,
  `product_tmpl_id/id` `init.<uuid>_product_template`). Odoo's basic
  pricelist grid requires that column, so an item seeded on the variant would
  show no product and could not be saved.
- **Changing prices.** Open Sales > Configuration > Pricelists >
  Hospital tariff while the system runs, then edit an item's fixed price or
  add an item. The next order uses the new price. No build is needed, and a
  later seed keeps the change. Finance Officer and Financial Manager staff, and the
  hospital administrator, hold Odoo's advanced pricelists (the Finance Officer
  group implies `product.group_sale_pricelist`, D238 amendment 1). They also
  change the Discounted and Insured rates through each rule's form. Billing
  cashiers do not edit prices.
- **Loading a whole price list.** Use Odoo's native import on the pricelist
  items: Favorites > Import records, with the columns of the seed file. An
  import deliberately updates existing prices.

### Clinical charge propagation

Create or modify the clinical order in O3. The EIP correlates it to one Odoo
customer, visit quotation and canonical order line. Invoice, payment and stock
actions remain native Odoo operations. Never repair propagation by manually
editing source identity fields.

### Care package allocation after R2 activation

In the existing Odoo quotation, a Billing Cashier or Finance Officer selects
the care-package service product on every participating clinical line and
enters each explicit component amount through the native unit-price and
approved-discount fields. Do not add the package product as another quotation
line. Every component must be positive and their tax-exclusive,
after-discount subtotals must equal the displayed frozen package total before
confirmation or invoice creation can proceed.

If the package tariff changes while the quotation is still draft, clear and
reselect the package to snapshot the new native pricelist value, then explicitly
reallocate the lines. Never write the read-only total directly, guess a split,
or use zero-price component lines. After invoicing, use the existing approved
refund/credit-note workflow; native invoice `sale_line_ids` retain package
attribution without another invoice field.

### Visiting-doctor expense after R2 activation

Finance Officer configures the doctor's canonical OpenMRS Provider UUID and an
explicit no-fee, fixed or percentage rule on the existing partner form. On the
company form, configure one active expense account, one active general journal
and the company partner's real timezone. Do not use an account-name/code
fallback, a vendor bill, employee expense, commission settlement or manual
completion entry.

A completed OpenMRS Procedure must have exactly one ServiceRequest, one
Practitioner performer and the same patient/visit/encounter/on-site location as
its retained clinical request line. The existing EIP submits that clinical fact
to Odoo. The sale line becomes billable; Odoo either posts the native
expense/payable entry, records deliberate `not_applicable`, or exposes one of
the bounded `pending` reasons without blocking care. Billing Cashier may read
the state and reason. After Finance corrects provider, rule, account, journal,
timezone, price or currency configuration, use **Retry Doctor Fee** on that
pending line. The action cannot re-rate accrued, reversed, not-applicable or
poisoned history.

Do not retry poison by clearing fields or queues. Same-version conflicting data,
changed immutable correlation and physical source deletion require clinical
review and a higher authoritative OpenMRS version where correction is possible.
An explicit clinical void reverses the one active accrual through native Odoo
reversal. A later patient refund does not reverse the doctor's earned payable;
Finance handles any paid-doctor recovery through ordinary reconciliation.

Release convergence holds `eip-odoo-openmrs`, upgrades Finance first, then runs
two separate readbacks before restarting the pair:

- `doctor-fee-odoo-boundary-readback` requires addon `17.0.2.1.11`, every
  nullable field, the canonical RPC and the retained first-completion watermark;
- `doctor-fee-route-readback` requires exactly one assembled
  `eip-odoo-openmrs` JAR and records its SHA-256 identity.

The watermark is the earliest retained completed sale line, not an operator-set
parameter. Before any completion it is absent and a compatible predecessor may
be selected. After the first admitted completion, an older route is rejected.
Never reset offsets, delete a line, erase the watermark or partially restore
OpenMRS, Odoo, the pair database or `eip-home-odoo` to force a rollback.

### Bed occupancy charge recovery

OpenMRS Ward remains the only clinical command surface. The existing EIP calls
`srx.bed.occupancy.srx_apply_bed_occupancy(payload)` and Odoo exposes the
resulting read-only occupancy rows under Hospital Finance. Never create or edit
an occupancy row or its source-linked sale line manually.

Handle visible states through their existing owner:

- `open` needs no action; no charge exists until the clinical interval closes.
- `mapping_pending`, `coverage_pending` and `unpriced` require correction of
  the native patient/product mapping, explicit visit selection or pricelist,
  followed by ordinary EIP replay. Finance reconciliation is not a bypass.
- `poisoned` is terminal evidence of a physical delete, digest collision or
  changed immutable identity. Preserve it and correct the owning source or
  escalate reconciliation; never delete the row or reset an offset.
- `reconciliation_required` means a native invoice already contributes to the
  line. For an increase, use the sale order's ordinary invoice action for the
  exposed remainder. For a reduction or void, submit and separately approve
  the existing refund request, then post its linked credit note. Finance may
  run **Reconcile Native Accounting** only after those native records exist.
- `cancelled` is an unbilled void or zero post-cutover duration. A draft-order
  line is removed; a confirmed-order line is retained at zero quantity by
  Odoo's native deletion guard. `reversed` is a billed void whose approved
  credits reduce native net quantity to zero.

The reconciliation action never creates, posts, pays or reconciles an account
move. Confirm the same patient, visit, company, currency, Day product and sale
line on every supplemental invoice or credit note. The latest adjustment link
is a convenience readback; Odoo's complete move and reversal lineage remains
the accounting history.

During release convergence, keep the existing EIP stopped while Claims is
upgraded. Read back addon version `17.0.1.3.0`, model
`srx.bed.occupancy`, method `srx_apply_bed_occupancy` and the existing nonempty
`srx.bed.occupancy.cutover_at` value before restarting that same EIP. A later
release-owned active-assignment migration supplies forward cutover events.
Do not set the parameter manually or overwrite a retained value.

### Clinical fulfillment propagation after RC3 activation

Record MedicationDispense or MedicalSupplyDispense through its owning OpenMRS
clinical workflow. The asynchronous pair applies only the committed fact and
calls `stock.picking.srx_apply_clinical_fulfillment(payload)`. Odoo resolves
the configured UUID location, selects lots by FEFO and validates native
pickings/moves. Never compensate by editing a quant, invoking an old Stock
Management writer or guessing an OpenMRS lot.

For a retry, compare resource UUID, numeric source version and digest. Exact
same-version/same-digest replay and older versions are no-ops; an equal version
with a different digest is terminal poison. Quantity corrections create only
the required delta or linked return. A post-invoice physical return creates a
manual credit-note activity assigned to an active Finance Officer; it does not
silently change accounting or rewrite the already billed sale quantity.
Multiple fulfillment UUIDs under one clinical request are independent partials
whose current quantities sum against the one retained requested-quantity cap.
Never collapse them into one fulfillment identity.

Do not automatically apply a fulfillment to a line carrying the former
singular fulfillment UUID/type fields. That is a pre-cutover line and requires
bounded manual reconciliation; deleting its lineage to force replay is not
permitted.

MedicalSupplyDispense means patient consumption and may be cumulatively
partial. Ward replenishment is a native Odoo requisition and internal transfer,
not a clinical dispense.

If the retained mapped locations contain no positive usable stock, establish
the proof fixture through native Odoo S06 opening-stock/stocktake or S07
purchase-receipt workflow using the appropriate ordinary role. Never create or
edit `stock.quant` directly, seed SQL or reset retained inventory merely to
make a dispense test pass. The `d96a94d` pre-proof readback found zero products
with positive unreserved internal stock across all six mapped locations.

MedicationDispense propagation requires the committed FHIR resource's numeric
`meta.versionId`; MedicalSupplyDispense propagation requires the committed
order-expansion `revision`. Never synthesize either value. Before the forward
watermark, release convergence must show `medication_dispense.date_created` and
`date_changed` as `datetime(3)`. The upstream `datetime(0)` schema can collapse
two legitimate updates into one version and create false poison. The exact
upstream FHIR EIP library has no MedicationDispense watcher, so the existing
pair's one Debezium consumer captures the core row identity and operation and
then rehydrates the canonical FHIR resource; the supply path reads its revision
from the canonical REST resource. Neither processor may depend on CDC
`currentState`, because the persistent sender retry row does not retain that map
across retry or restart. A newer hydrated representation is safe because Odoo
is the final version gate. A missing row or physical delete is an invalid
source state, not an implicit return. Record a correction or return through the
owning clinical workflow so Odoo can apply a versioned delta and native linked
return.

OpenMRS concept UOM UUIDs resolve only as the exact Odoo external ID
`init.<uuid>`. Do not fall back to display names or assume a one-to-one unit
conversion. FHIR epoch-millisecond versions exceed a four-byte integer; Odoo
stores their decimal representation losslessly and compares it numerically.

The EIP call uses only the canonical snake-case payload documented in the
architecture page. Treat returned `applied`, `noop` and `noop_older` statuses
as successful acknowledgements. Treat `poisoned` as terminal: retain the event
and non-PHI reason, stop later versions for that resource and investigate the
same-version digest conflict. Do not clear the Odoo event record to retry it.
The terminal event is authoritative Odoo application state, while transient
call failures remain in `sender_retry_queue`. Do not turn a terminal poison
into an endless transport retry.

A `blocked` fulfillment (HIS-0020-D-229) is a correctable condition, not a
failure to clear. Pharmacist, Storekeeper and Inventory Manager see it under
Inventory → Reporting → Clinical Fulfillment Events with its
`blocked_reason`, and correct its cause through ordinary work:

| `blocked_reason` | Correction |
|---|---|
| `insufficient-stock` | Receive or transfer usable, unexpired stock into the dispensing location |
| `unit-not-product-unit` | Correct the dispense quantity unit to the product's own unit in O3 Dispensing |
| `item-not-mapped` | Map the dispensed drug or supply to its Odoo product through the catalogue owner |
| `mixed-product-dispense` | Return the other product's dispense before dispensing a substitute on the same prescription |
| `exceeds-prescribed-quantity` | Correct the dispense to within the prescribed quantity, or have the prescriber revise the order |

The EIP retries the committed event every 30 seconds against the current
dispense version and applies it once corrected. Never edit the event, clear
the retry row or adjust quants directly.

Drug and supply charges invoice the dispensed (delivered) quantity. A
MedicationRequest ordered in a unit other than the product's own unit — for
example a dose unit such as milligram for a product stocked per pack — stays
`mapping_pending` with detail `unit_not_product_unit` and creates no charge;
the prescriber revises the order with the product's unit.

### Propagation capacity and backlog handling

This pair has one sequential consumer. Its configured mechanics are a 2,048
record Debezium batch, a maximum 1,000-row primary queue read every second and
retry polling after 30 seconds and then every 30 seconds. Those values do not
mean 1,000 effects per second: each row waits for canonical OpenMRS hydration
and the complete atomic Odoo transaction. OpenMRS FHIR hydration, OpenMRS REST
hydration and Odoo XML-RPC each use the same 10-second connect and 30-second
request/reply limits. A timeout is retained retry work; it is not permission to
add a worker, bypass ordering or change a build parameter. Retry cadence is
fixed in the pair's source and Compose assembly; it is not an operator
build-time tuning switch.

Observe `/eip-home/.offsets.txt`, `/eip-home/.history.txt`,
`debezium_event_queue`, `sender_retry_queue`, oldest event age, attempt counts,
EIP health/metrics and correlated Odoo fulfillment events and native moves.
Backlog is retained work, not a deployment availability failure. Do not stop
OpenMRS/Odoo, clear a row, reset an offset or increase concurrency to make the
queue appear empty. Escalate growing depth/age, repeated hydration or XML-RPC
failure, and Odoo transaction latency as one end-to-end propagation incident.

Before final closure, run the maximum intended concurrent medication and supply
dispense workload on the exact final release, record throughput and
source-to-move latency, then restart the EIP while backlog exists and prove it
catches up with the same offsets, ordering and native effects. Any batch, poll,
retry, parallelism or consumer-count tuning is an architecture change and must
not be improvised in a release build.

### Order-entry reads after RC3 activation

The owning O3 patient-orders surface sends only the exact authenticated POST
searches in the contract. A missing, ambiguous, forbidden, malformed,
rate-limited or failed upstream result renders the hint unavailable; it must
not be displayed as zero and must not block clinical order submission. A valid
numeric zero remains visible as zero. The read path never reserves stock.

Reject any observed GET-by-code fallback, browser-to-Odoo request, logged
patient context, public FHIR Invoice route, POS receipt projection or write
operation.

The OpenMRS FHIR Proxy owns the public admission boundary for
`ChargeItemDefinition`, `InventoryItem` and `Invoice`: maximum four concurrent
requests, 60 requests/minute with burst 10, 8 KiB request bodies, 10-second
connect and 30-second response limits. Invoice requires the distinct `Get
Invoice` privilege and reaches `fhir-odoo` only as POST `Invoice/_search`; use
the `_id` form field for a logical-ID lookup. A 429, 503 or 413 is a bounded
unavailable result, never zero and never a reason to call Odoo directly.
The FHIR Proxy OMOD requires Initializer 2.12.0. The assembled Authentication
2.3.0 module declares awareness of FHIR Proxy so its OAuth Bearer filter runs
first. OpenMRS prepends mappings from later-loaded modules, so FHIR Proxy must
not require Authentication: that dependency reverses the request filters and
causes an authenticated Invoice search to fall through to FHIR2 as an unknown
resource. The proxy then validates the three release-owned privilege properties
plus the exact admission/timeout envelope at startup. `fhir-odoo`
applies the same 10-second connect and 30-second
request limit to every call through the source-built Odoo Java 3.3.5 client,
including authentication. A module-start failure or noncanonical timeout value
is a failed release; do not repair a privilege or tune a timeout manually.
`fhir-odoo` must have `traefik.enable=false`, no `web` network attachment and
no router rule. Its internal four-request gate mirrors the proxy ceiling and
returns `SRX_FHIR_ODOO_CONCURRENCY_LIMIT` before opening another Odoo session;
any direct public hostname or accumulating post-timeout work is a failed
boundary, not an alternate diagnostic path.

During exact-release proof, drive all three resources concurrently through the
authenticated OpenMRS path. Record 2xx/4xx/429/503 counts, end-to-end latency,
OpenMRS servlet threads, `fhir-odoo` resources and Odoo database pressure.
Confirm rejected requests never reach `fhir-odoo`, response headers are limited
to the contract allowlist, no cookie or server header escapes, and capacity
recovers after timeout and saturation without a leaked session or admission
permit. Do not tune these limits during the build.

### O3 cashier desk (HIS-0020 D218)

The clerk and cashier collect, print, request and receive money in O3; Odoo
records all of it natively.

- **Assignment.** An O3 cashier holds two staff collections: Billing Cashier
  (Odoo group) and Cashier Desk (OpenMRS role `Organizational: Billing Cashier`,
  home dashboard `cashier-desk`). A registration clerk who collects cash holds
  Registration Clerk and Billing Cashier. Both OpenMRS roles carry
  `Collect Outpatient Cash` and `View Patient Financial Status`.
- **Cash session.** On the Cashier desk dashboard the cashier opens their own
  session on a free cash desk with the opening cash, and closes it with the
  counted cash. Odoo allows one open session per desk; add further desks as
  native `pos.config` records in Odoo when several cashiers work at once.
- **Collection.** Collect cash (patient chart or the Service Queues payment
  column) opens the tender: Odoo's price, the amount tendered and the change due.
  Only the price is posted. After collection, Print receipt reads the POS order.
- **Requests.** Request discount (unpaid consultation) and Request refund (whole
  posted invoice) submit native requests. Finance Officer or General Manager
  approve or reject them on the Cashier desk dashboard or in Odoo; the requester
  never decides their own. Refund completion (the outbound payment) stays in Odoo.
- **Deposits.** Record deposit posts a native cash customer payment and a posted
  patient deposit; the chart lists each deposit's available amount.

### Ordinary role separation after RC3 activation

Assign Billing Cashier, Finance Officer, Pharmacist, Storekeeper, Inventory
Manager and Procurement Officer separately. Mutation access is location and
operation-type scoped. Pharmacist and Storekeeper report readers may view
patient-identifiable fulfillment across configured hospital locations, but
that exception never widens mutation access. Model-level guards keep correlated
clinical sale orders and lines read-only for those report-only roles even when
native additive access rules would otherwise permit a mutation. A requester
cannot approve their own discount or refund.

Decision 0011 fixes one canonical Odoo application user for the existing
`eip-odoo-openmrs`, internal `fhir-odoo` and OpenMRS ERP consumers. The module
upgrade assigns both `SRX Clinical Fulfillment Integration` and `SRX Financial
Read Facade` directly to that exact `base.user_admin` identity. They are hidden
technical method gates, not staff roles; an ordinary or SSO-projected Odoo user
receiving either grant is a failed configuration.

Use **Hospital Finance → Discount Requests** for a product-line discount on a
draft quotation or draft customer invoice and
**Hospital Finance → Refund Requests** for a partial or full refund. Approval
creates a draft credit note; a Finance Officer still posts it, records and
fully reconciles the native refund payment, links that payment to the request
and then completes the request. Never create a hospital credit note directly.

Use **Inventory → Operations → Stock Requisitions** for pharmacy or ward
replenishment. The requester enters a configured hospital source, their
assigned destination, the source warehouse's internal operation type and
requested quantities. A different Inventory Manager may return it with a
decision note for revision, reject it or record partial approved quantities. A
Storekeeper creates the native transfer, processes its lots through the normal
Inventory UI and completes the requisition only after the full approved
quantity is Done with no active backorder.

Use **Inventory → Reporting → Clinical Reports** for Dispensing Logs,
Prescribed Drugs, Fulfilled Prescriptions and Non-Fulfilled Prescriptions.
These actions read native correlated records and show the canonical hospital
location for issues and returns. Do not export them into a second operational
ledger.

Use **Inventory → Reporting → Warehouse Reports** for the ten S16 warehouse
outcomes. Every action has a fixed domain, a read-only list or pivot and native
export. Clearing a favorite or search filter cannot broaden a named outcome
into another report. Inventory Manager is the ordinary-role owner; native
record rules limit report rows to the manager's assigned locations and
operation types. Native hierarchy ancestors needed to resolve those locations
are readable but remain outside mutation scope and do not expose unmapped
sibling locations.

| Outcome | Authoritative Odoo rows and fixed meaning |
| --- | --- |
| Stock Status | Internal `stock.quant` rows, with on-hand, reserved and available quantities by product, location and lot. |
| Stock Consumption | Done `stock.move.line` rows from an internal location to a non-internal location, defaulted to product/month pivot totals. |
| Stock Receipt | Done move lines from a non-internal location to an internal location, defaulted to destination/month. |
| Stock Issue | Done move lines belonging to a native outgoing operation, defaulted to source/month. |
| Stock Forecast | Storable `product.product` rows with native on-hand, free, incoming, outgoing and forecasted quantities. |
| Stock Expiry and Expiry Forecast | Positive internal lot quants with an expiration date; the same view exposes explicit Expired, Upcoming Expiry, expiration-date and removal-date filters. |
| Stock-Out | Native per-location reorder rules whose stored quantity to order is positive, including on-hand, forecast, minimum, maximum and reorder quantities. |
| Stock Transfer Out | Done internal-to-internal move lines, defaulted to source/month. |
| Stock Transfer In | The same authoritative internal transfer rows, defaulted to destination/month. |
| Most/Least Moving Items | Done internal-to-non-internal move lines in the native product pivot, with shared Most Moving and Least Moving order favorites. |

Use the product, category, source, destination, lot and date controls on the
move reports to reproduce a bounded legacy report request. Use the location and
date controls on status and expiry reports. A warehouse report never reads an
OpenMRS Stock Management table, report job or generated file. Native **Moves
History** remains the location-filtered bin-card and stock-card owner, and
native Inventory Valuation remains the financial valuation owner.

### Internal claims

1. Create the payer partner and mark it as a payer.
2. Create its plan and the patient's coverage.
3. Record eligibility and prior-authorization requests/outcomes when required.
4. Create a claim, add its lines, validate it, then **Finalize Internally**.
5. Record approved, paid and patient-responsibility amounts before selecting
   the corresponding manual adjudication action.
6. Record appeals and remittances through their own Odoo records.

`ready` means internally complete, not sent to a payer. No supported action
contacts a payer.

Before validation, confirm that payer and patient percentages total 100, the
coverage is active for the patient and service date, and the claim uses the
plan currency. When the plan requires them, eligibility must be recorded for
the same OpenMRS visit and authorization must be approved, unexpired and
sufficient for the expected payer share. Validation writes the configured,
currency-rounded patient percentage to each claim line as its starting copay.
Correct configuration or evidence and validate again; do not create a fallback
coverage, duplicate claim or payer invoice.

If a plan has a positive annual limit, Odoo reserves payer share when a claim
is validated and consumes approved amount after adjudication for that exact
coverage and Gregorian service year. Denying or cancelling releases the
reservation; paid claims continue to count once. A zero limit is unlimited.
An annual-limit rejection writes no partial balance: review the existing claim
states and amounts, correct only erroneous native claim facts through their
allowed workflow, and retry the intended claim action. Do not create a balance
row, duplicate claim or manual database adjustment.

Submitted patient/visit/coverage/authorization/date/currency and claim-line
facts cannot be changed after validation. Cancel an erroneous unpaid claim and
enter a new correctly identified claim instead; preserve the original audit
history. Adjudication, denial, response and remittance remain their existing
editable facts.

### Prepared ETA receipt

Completing a POS payment prepares one receipt. Open **Hospital Finance → ETA
eReceipt Drafts**, inspect the digest/payload and use **Download JSON** when an
internal copy is required. There is no supported Submit action.

## Verification

After the release-forming build's module gate, require all of the following:

- the three modules report their new installed versions;
- the Claims, Coverage, Eligibility, Prior Authorization, Appeals and
  Remittances menus open for a Billing Administrator;
- claim/appeal finalization stores FHIR and creates no outbox row;
- a paid POS order creates one `prepared` receipt and repeated preparation
  returns the same record;
- the ETA cron is inactive and the container environment reports the transport
  switch false;
- there are no pending/processing/retry claim, appeal or ETA outbox events;
- OpenMRS-to-Odoo create/update/discontinue/cancel/reopen propagation still
  passes with no duplicates;
- O3 financial status remains read-only;
- browser and origin logs show no payer or ETA network request.

RC3 equivalence additionally requires:

- exact six-row OpenMRS UUID-to-Odoo internal-location readback;
- role and negative cross-location mutation tests for all six ordinary roles;
- immediate self-pay through POS and deferred/insured billing through customer
  invoices, including separately approved discount/refund and no self-approval;
- ten warehouse and four clinical report outcomes, including location-filtered
  native Moves History/export for bin and stock cards;
- idempotent MedicationDispense and MedicalSupplyDispense effects, FEFO lots,
  partial cumulative supply fulfillment, correction deltas and linked returns;
- exact price/availability POST searches and FHIR Invoice read/search, plus
  rejection of old GET, writes, public access, aliases and legacy-table reads;
- one recorded forward watermark and persistent offsets, history,
  pending/retry/poison state across restart;
- for the historical RC3 campaign, exact corrected 37/48 predecessor proof,
  exact 35/46 final proof and a fenced predecessor rollback followed by
  reactivation of the identical 35/46 release.

Use direct local system Chrome for the rendered `sekmet-50` Odoo journey and
the established W2-W6 Clinical/Odoo propagation scenarios. Backend and database
checks remain VPS-only.

## Troubleshooting

- **O3 cashier desk says a desk is already in use:** Odoo allows one open session
  per POS configuration. Use another free desk, or add a desk in Odoo Point of
  Sale; never close another person's session from O3 (HIS-0020 D218).
- **Collect cash answers `pos_session_required`:** the collector has no open
  session of their own. Open one on the Cashier desk dashboard.
- **Cashier-desk calls answer "does not map to exactly one active Odoo user":**
  the person has not yet signed into Odoo once, which is when Odoo creates their
  user, or their OpenMRS email differs from their Keycloak email.
- **New fields or views are absent:** the release-owned full-addon upgrade gate
  failed or was bypassed. Reject the deployment and rerun `build` or
  `deploy-release`; do not repair selected modules manually.
- **ETA records retry or contact a remote host:** reject the candidate. Confirm
  the cron is inactive and `SRX_ETA_TRANSPORT_ENABLED=false` inside Odoo.
- **A claim says submitted:** retained-state migration did not execute. Do not
  add a compatibility label; complete the versioned module upgrade.
- **Duplicate visit order error:** inspect the EIP's retained cancelled-order
  reactivation path. Do not relax the one-order-per-visit constraint.
- **O3 billing widget fails while Odoo works:** inspect the authenticated
  OpenMRS ERP read façade and its Odoo XML-RPC identity; do not add a browser
  client that calls Odoo directly.
- **Clinical fulfillment is pending or poisoned:** inspect the pair's retained
  event ID, version, digest and non-PHI reason plus Odoo readback. Do not clear
  offsets/queues or replay pre-watermark history.
- **Doctor fee is pending:** inspect the sale-line reason and correct only the
  named native provider/rule/account/journal/timezone/price/currency owner, then
  use the Finance Officer retry action. Do not create a manual payable.
- **Doctor fee is poisoned:** preserve the digest and accounting lineage;
  reconcile the clinical source and wait for a higher authoritative version.
  Never clear the row or retry queue to make the state disappear.
- **Doctor-fee release readback fails:** use the named Odoo-boundary or route-JAR
  gate to distinguish registry/schema/RPC failure from artifact assembly. Do
  not restart the EIP or activate selected files manually.
- **A deployment rollback is needed:** use the exact release and persistent-data
  compatibility checks in the [release runbook](vps-build-release-deploy.md).
  Fence fulfillment writes and preserve EIP offsets, history and queues. The
  old 37/48 predecessor was a bounded RC3 cutover target, not a standing
  rollback target for the current release.
