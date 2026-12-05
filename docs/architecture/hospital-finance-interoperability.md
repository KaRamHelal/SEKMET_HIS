# Hospital finance and inventory interoperability

## Purpose and ownership

The imported Ozone OpenMRS/Odoo route supplied basic partner and sale-order
projection. SEKMET requires stable patient, visit, clinical-source and
fulfilment identity so a clinical change can be retried, revised or
discontinued without duplicating or corrupting financial or inventory records.
The SRX hospital-finance subsystem and the native Odoo stock owners are the
supported extension points that supply that contract.

The RC3 boundary was accepted in Golden v3 and remains part of the accepted
Golden v4 application baseline. Subsequent HIS-0020 R2 signed-request work
has a separate source and runtime status in its current progress.
Source presence alone does not establish its exact-release proof.

During RC3 convergence, the retained corrected 37/48 predecessor kept those
two deprecated OMODs for provenance and negative proof while
`billing.started=false` and
`stockmanagement.started=false` keep their application behavior inactive.
OpenMRS Core builds startup-order edges only between modules that are actual
startup candidates. A loaded-but-stopped optional module therefore cannot
deadlock a module such as Initializer that remains aware of it. Normal
required/aware ordering is unchanged when both modules are candidates. This
does not activate either deprecated module, remove its source or mutate its
persistent rows. The final source removes only their runtime assembly; their
source, tests, import provenance and persistent rows remain retained.
The final Initializer changelog also reapplies scheduler deactivation after
de-assembly on every OpenMRS initialization. This `runAlways` change is
separate from the earlier
predecessor stop change because Stock Management's own final module upgrade
or a deliberate compatible-predecessor switch could subsequently restore its
asynchronous batch/report task. The retained
scheduler rows remain audit history, but every
`org.openmrs.module.stockmanagement.api.jobs.*` row is stopped and loses its
start-on-startup flag.

It is one cross-component subsystem, not four competing implementations:

| Concern | Owner | Responsibility |
|---|---|---|
| Clinical record and clinical mutation | OpenMRS | Patients, visits, encounters, orders and fulfilment resources |
| Clinical-to-financial and clinical-to-stock propagation | `eip-odoo-openmrs` | Consume OpenMRS events, map canonical identity and call bounded Odoo XML-RPC methods |
| Financial record and workflow | Odoo | Customers, quotations, charges, POS, invoices, credit notes, payments, deposits, claims and receipts |
| Inventory record and workflow | Odoo | Products, warehouses, locations, lots, quantities, reservations, pickings, moves, valuation, procurement and reports |
| Clinical financial and inventory display | Existing OpenMRS/O3 owners | Read narrow Odoo projections; never write or reserve financial or stock state |
| Synchronous O3 read boundary | OpenMRS FHIR Proxy and `fhir-odoo` | Authenticate, validate and expose bounded FHIR reads backed by Odoo |
| Analytical projection | Debezium, Kafka Connect and Flink | Observe committed OpenMRS/Odoo database changes without becoming an operational writer |

The machine-readable field and boundary contract is
[`contracts/hospital-finance.yaml`](../../contracts/hospital-finance.yaml).
Its additive route and model inventories live beside it in
[`contracts/hospital-finance-inventory.json`](../../contracts/hospital-finance-inventory.json),
which is invariant-gated rather than protection-gated so ordinary slices extend it
without a promotion round trip. Ownership, prohibited parallel owners and transport
boundaries stay in the protected contract.

## R2 signed clinical-request boundary (source candidate)

OpenMRS remains the signed order owner. The existing ServiceRequest and
MedicationRequest routes in `eip-odoo-openmrs` admit only the canonical
fulfilment selection and derive `cancel` only from the route's explicit delete
event. A hydrated cancelled or revoked status is still an upsert. A
discontinued order arrives as that explicit `cancel` of the original request
at its unchanged source version; Odoo cancels its draft provisional charge (or
marks it `reconciliation_required` once dispensed) instead of treating the
same-version digest difference as poison (HIS-0020-D-229). Direct-paid
external work returns before any Odoo call.

Hospital-responsible work uses one call to
`srx.clinical.request.srx_apply_clinical_request(payload)` and one Odoo ORM
transaction. The existing Patient CDC route remains the only patient-partner
writer; an absent projected patient is stored as `mapping_pending`. The request
path does not create or update a partner. Service requests use the mapped
product's native sale UOM. Medication requests hydrate the native OpenMRS order
through the existing REST client and map `quantityUnits.uuid` to the existing
Initializer-owned `init.<concept UUID>` UOM identity. No terminology code or
display is used as UOM identity.

The existing single-company setting remains authoritative. With encounter
location mapping disabled, `base.main_company` must resolve to exactly one
positive company ID; with it enabled, the encounter location UUID must resolve
to exactly one company. Every admitted request still requires a real encounter,
visit and encounter location. There is no Odoo current-company fallback.

The XML-RPC acknowledgement has exactly eight scalar fields: `status`,
`resource_type`, `resource_uuid`, `source_version`, `digest`,
`conflict_digest`, `state` and `detail`. The EIP validates identity,
version/digest relationships and the finite disposition before acknowledging
its durable queue record. `mapping_pending` and `unpriced` are durable
no-commercial-effect states. `poisoned` and `reconciliation_required` are
durable Finance-owned manual dispositions, not generic retry loops.

The existing clinical-request form and `action_reconcile` own recovery. Poison
review clears only the sticky state and retains the conflict digest, detail and
normal Odoo audit fields. Replacement recovery retains both request identities
and the replacement edge, corrects native commercial facts through their normal
workflows, applies the incoming request, then retires only a safely provisional
predecessor. No recovery table, queue, role or alternate endpoint exists.

Release convergence stops and holds only `eip-odoo-openmrs` before the existing
Odoo addon upgrade, reads back the exact model and method, and then recreates
the exact-release EIP. Once the active release source descends from commit
`4dcd32bf9117e749998bc4363631af10915d2e8c`, selection of a source that does
not descend from that commit is rejected before activation. This uses existing
manifest `sourceRevision` and Git ancestry; it adds no business-data watermark
or manifest field.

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

The finance EIP currently uses Odoo's standard `/xmlrpc/2/common` and
`/xmlrpc/2/object`
interfaces. Installed addons extend the native ORM models, so their fields,
constraints and method overrides apply equally to EIP calls and native Odoo UI
actions. The addons expose no alternative OpenMRS, SENAITE or Analytics client.

RC3 extends the same pair with one narrow stock method,
`stock.picking.srx_apply_clinical_fulfillment(payload)`. It does not grant the
EIP arbitrary quant, valuation or model writes. Native validated pickings and
moves remain the only warehouse and valuation writers. The Odoo method and its
two source callers exist in source. Both are fed by one retained raw-CDC
destination because the exact `camel-openmrs-fhir` 4.3.0 dependency has no
`MedicationDispense` enum value or router; declaring that resource in
`EIP_FHIR_RESOURCES` was silently ignored and could never produce the former
`direct:fhir-medicationdispense` route input. The corrected pair watches the
core `medication_dispense` and order-expansion `medical_supply_dispense` tables,
then hydrates each committed resource through its canonical OpenMRS API.
MedicationDispense propagation is proven live on release
`git-ecd481e1f81f-20260927T202839Z-2704530` (HIS-0020-D-229): substitution,
shortage then receipt, over-dispense then correction, and a stuck retry that
applied after the corrected EIP rehydrated it, each as native PHARM pickings
and delivered quantities. MedicalSupplyDispense, outage replay and capacity
remain unproven. Source presence is not evidence of activation.

The watcher and FHIR route library are no longer accepted as a mutable remote
snapshot. `integration/openmrs-eip` is the single squash-import of upstream
OpenMRS EIP commit `403fd1baa3015e69643496f81aef758a7f47a150`, the commit that
produced the previously observed timestamped 4.3.0 snapshot. It participates in
the same source reactor as `eip-odoo-openmrs`; the route may not resolve a
different remote `4.3.0-SNAPSHOT`. The component lock and import provenance own
that correspondence. This adds no service, consumer or route: it source-closes
the existing watcher/Camel implementation whose queue semantics are inventoried
below.

The synchronous read path is source-closed as well. `fhir-odoo` previously
declared the published `com.odoojava:odoo-java-api:3.3.5` binary while the
repository's claimed `integration/odoo-java-client` source owner pointed at an
unrelated empty repository. The reactor now builds the exact upstream 3.3.5
source from `odoo-java/odoo-java-api` commit
`a99e107602f983ab2e6adbe5e4b7c22679f7043b`. Its common, object, database,
report and JSON-RPC clients all receive the same 10,000 ms connect and 30,000
ms request/reply policy from `fhir-odoo`; the service refuses to start with a
different envelope. This replaces dependency ambiguity without adding a
client, route or boundary. Odoo 10 and later object reads explicitly retain
Odoo's native `_classic_read` mode so many-to-one values keep the standard
`[id, display name]` shape. The shared read performs no relation-name lookup.

### Bed occupancy commercial boundary

R2 adds no new application pair. OpenMRS Bed Management remains the clinical
owner of each `BedPatientAssignment`; the existing `eip-odoo-openmrs` raw CDC
route forwards its exact current interval to the single Claims-owned
`srx.bed.occupancy` row. That row is correlation and recovery state only.
Native Odoo Sales and Accounting remain the commercial facts.

The first accepted interval freezes one mapped BedType service product, native
Day UOM, patient pricelist, applicable rule, currency, positive daily rate and
the visit's explicit self-pay or coverage selection. An open interval has no
charge line. A closed interval uses exact elapsed UTC seconds divided by 86,400
on one sale line. Replays and revisions retain that line and assignment UUID;
physical delete is visible terminal poison rather than a guessed clinical void.

Before invoicing, an interval correction changes the one provisional line.
Draft-order voids remove that line. Once an order is confirmed, Odoo's native
line-deletion guard instead retains it at zero quantity and cancelled charge
state. A locked order uses native unlock/write/relock in the same transaction
and returns to its prior lock state.
After invoicing, the occupancy row changes only its desired interval and enters
`reconciliation_required`. A positive difference remains native
`qty_to_invoice` for an ordinary supplemental invoice. A negative difference
or void requires the existing approved refund request and linked credit note.
The Finance action may converge the same line and read back those posted moves,
but cannot create or post an account move. No O3 billing writer, controller,
FHIR surrogate, second EIP, adjustment ledger, cron or queue is introduced.

Fresh installation and retained upgrade set
`srx.bed.occupancy.cutover_at` only when absent. It clamps billable duration
for pre-cutover active assignments; it does not rewrite source start time or
retained sale/accounting records. Source implementation is not runtime proof;
the exact addon upgrade, held-EIP cutover, replay and accounting readbacks
remain release gates.

## Product catalogue propagation and query-scale inventory

Odoo remains the catalogue owner and the existing scheduled
`ProductSynchronizer` remains the only Odoo-to-OpenMRS drug propagation path.
The exact `d96a94d` predecessor exposed a 30-second timeout before the
synchronizer could receive its Medication bundle. The cause was an N+1 read in
`fhir-odoo`: after one product search it issued one `ir.model.data` lookup for
each returned product. With 354 retained drug products this meant roughly 355
Odoo object calls before bundle serialization. The correction keeps the same
resource, mapper, external identifiers and downstream synchronizer, but loads
all product external identifiers with one `res_id in (...)` query.

Medical-supply orderables use a different existing upstream boundary and do
not participate in the drug synchronizer. OpenMRS owns the seven members of
its `Medical Supplies` concept set; `SupplyRequestRouter` places the canonical
member concept UUID in `SupplyRequest.item`, and the Odoo EIP resolves that
same UUID as the product external ID. The Odoo Initializer therefore owns one
stockable materials-category product for every member in
`product_variant/medical_supplies.csv`, with the same supported purchase and
sales UOM. `tools/check-seed-data.py` requires the executable Odoo identities
to match the OpenMRS set exactly and rejects a missing, extra, non-stockable or
unresolvable-UOM row. This is catalogue convergence inside the existing Odoo
owner; it adds no reverse synchronizer, alias or EIP route.

This inventory covers the full catalogue path and the adjacent `fhir-odoo`
result-set loops inspected with it:

| Touchpoint | Canonical query or transaction shape | Scale and failure handling |
|---|---|---|
| `fhir-odoo` authentication | One bounded Odoo authentication per internal request, cleared with the existing request-scoped session. | The existing four-request admission gate and 10,000/30,000 ms transport envelope are unchanged. Authentication failure returns a bounded non-PHI OperationOutcome. |
| Drug category | Resolve the configured category external ID once and cache the resulting Odoo category ID in the service instance. | Missing or ambiguous category identity fails the whole read; no category-name fallback exists. |
| Products | One `product.product.search_read` selects active and inactive products in that exact category. | The upstream Medication contract returns the complete catalogue rather than a page. Corrected-image timing at the retained 354-product scale remains an exact-release gate; increasing the timeout is not a correction. |
| Product identities | One `ir.model.data.search_read` uses `model = product.product` and `res_id in` all returned product IDs, then indexes the result in memory. | An unexpected or duplicate identity fails closed. A product genuinely absent from the batch receives one UUID through the existing Odoo external-ID create owner; no per-product read is permitted. |
| Bundle mapping | Pure in-memory mapping emits the same FHIR Medication resources and existing OpenMRS medicine extension. | Mapping performs no further Odoo call. The existing concept-source, concept-code and strength fields remain authoritative. |
| Scheduled EIP synchronization | The existing `ProductSynchronizer` reads the one bundle, then preserves its per-drug OpenMRS existence/retirement check and FHIR update transaction. | Those per-drug boundary transactions are deliberate synchronization and failure-isolation units, not hidden row hydration. Batching them would change upstream write and partial-failure semantics and is not authorized by this query correction. A failed scheduled run is logged and retried only by the existing schedule; no second queue or route is added. |
| Invoice projection scan | Invoice search performs one bounded count, one maximum-50-row page read and one batched line read for all selected invoices. | The existing 50-invoice, per-invoice-line and per-page-line integrity caps prevent an N+1 line query and bound hydration. |
| Price and availability projection scan | Each exact hint request invokes one bounded Odoo model method for one orderable and context. | There is no result-set loop or secondary per-row lookup. Existing admission, timeout and no-store behavior applies. |

The scan found no second result-set loop issuing repeated Odoo reads inside
`fhir-odoo`. The imported Maven parent also resolved an obsolete Surefire
provider and reported the JUnit 5 Medication test class with zero executed
tests. Pinning the already-used Surefire 3.2.5 provider makes these tests real
when tests are explicitly requested; release builds continue to obey their
existing default skip policy.

The same live readback found a separate configuration blocker: all 354 drug
products had unique external identifiers but zero had the canonical concept
source/code fields populated, despite the retained two-row mapping file being
marked processed. The imported Odoo Initializer discarded the structured
result from `base_import.import.execute_import()`, returned success even when
that result contained import messages, and then wrote the file checksum. The
mapping file also sorted before `drugs.csv`, so an empty database could attempt
to update product external IDs before those products existed.

The corrected owner requires a structured result with a `messages` list, and a
message-free success must also contain an `ids` list. Every returned message,
including a warning, is a failed Golden convergence. It logs only model and
aggregate message counts, never row data or message bodies. The first failed
batch raises a non-PHI `RuntimeError`, aborting the initialization transaction;
no later batch or checksum write runs. The same two authorized rows are now the
single `zz_drug_concept_mappings_v2.csv` input. Its new filename both supplies a
fresh checksum identity for retained state and sorts after `drugs.csv` and
`lab_tests.csv` for empty-database convergence. The old file is not retained
as an alias or second import. Exact-release retained readback and completed
catalogue synchronization remain pending before B01/S01 can be accepted.

The same Initializer preprocessing path previously hid a second N+1: the
`ProductVariantLoader` `NO_UPDATE` rule queried `ir_model_data` once for each
mapped product row. At the retained catalogue size, processing `drugs.csv`
therefore added 354 direct SQL reads before import. `BaseLoader` now collects
all external IDs referenced by `NO_UPDATE` and `EXTERNAL_TO_INTERNAL_ID`,
requires their canonical `module.name` form, resolves them with one
parameterized composite `(module, name)` query per file and applies both rules
from that in-memory result. Matching by external-ID name alone is prohibited
because it can bind a different module's record. Query timeouts or cache tuning
are not corrections for this class of defect: whenever a multiplicative read
is suspected, the complete owning result loop and downstream calls must be
inventoried and the repeated hydration removed in source.

The complete Initializer result-loop scan found one other runtime database
loop: `LanguageLoader` searched and ran a language-install wizard once per XML
element. The current two-language input therefore performed two searches and
two translation transactions. The loader now de-duplicates the requested
codes, searches all inactive languages once and passes the complete recordset
to the one native multi-language wizard. No other Initializer runtime loop
contains a database read or write per result row; file discovery, CSV parsing
and in-memory field-rule loops are not database N+1 paths.

Fail-closed import code is insufficient if its owning release command accepts
a fatal Odoo shutdown as success. Odoo 17 can log both `Failed to load
registry` and `Failed to initialize database` yet return zero from a
`--stop-after-init` one-shot. Release-owned module reconciliation now tees that
one-shot through a private transient log, preserves any real process failure
and converts either fatal marker into a non-zero reconciliation result. The
existing lifecycle then records the exact `odoo-module-reconciliation` gate as
failed and stops before a release can become ready. This is lifecycle
validation, not a timeout or build retry.

SENAITE propagation is independent. A clinical ServiceRequest may be consumed
by both active EIPs, but `eip-openmrs-senaite` owns the laboratory copy and
`eip-odoo-openmrs` owns the financial copy. Neither addon talks directly to
SENAITE.

Each route JAR's `config/application.properties` alone owns the order types its
`ServiceRequestRouter` admits (`eip.test.order.type.uuid` and its imaging,
procedure and referral siblings). Compose must not pass these variables: Spring
binds an environment variable over the route configuration even when it is
empty, and an empty test type silently dropped every laboratory charge
(HIS-0020-D-237). `tools/check-hospital-finance-contract.py` refuses such an
override.

An orderable identifier is an OpenMRS concept or drug UUID, not necessarily an
RFC 4122 UUID: CIEL laboratory concepts use the 36-character form `785AAAA…`,
and Odoo maps them as `init.785AAAA…`. Every orderable validator in the price,
availability and charge path (O3 order hints, fhir-odoo, the Odoo EIP and
`srx_hospital_finance`) accepts exactly 36 hexadecimal digits and hyphens and
keeps the value unchanged. Resource, patient, visit, encounter and location
identifiers keep the strict RFC rule (HIS-0020-D-237 amendment 1).

## Clinical fulfillment propagation and maximum-scale inventory

This inventory is the complete asynchronous write path. It fixes ownership,
failure disposition and every state-bearing touchpoint; it does not claim a
throughput that has not been saturated on an exact release.

| Touchpoint | Owner and implemented behavior | Scale, ordering and failure handling |
|---|---|---|
| Clinical commit and version | OpenMRS commits `MedicationDispense` in core or `MedicalSupplyDispense` in Order Expansion. OpenMRS is the only clinical writer. The release-owned Initializer migration changes only the MedicationDispense `date_created` and `date_changed` audit columns from `datetime(0)` to `datetime(3)`, preserving the millisecond value that OpenMRS FHIR emits as numeric `meta.versionId`. OpenMRS startup fails the release if a loaded-but-stopped optional module blocks Initializer; container health and OMOD byte presence cannot substitute for that migration. | Only create/update commits are effects. Physical delete is invalid and fails closed; correction/return is a new versioned clinical fact. The precision migration and its Liquibase changelog row are required before opening the forward watermark: otherwise two legitimate updates in one second can produce the same version with different state and falsely poison the resource. |
| MySQL binlog | OpenMRS MySQL supplies committed row changes to the existing pair's one Debezium engine, server ID `27001`. | `snapshot.mode=schema_only`; no historical data snapshot or replay. Binlog retention bounds recoverable downtime after the recorded forward watermark. |
| Watch set and consumer | The same `eip-odoo-openmrs` consumer adds `medication_dispense` and `medical_supply_dispense` to the tables already derived for supported FHIR resources. | One consumer identity, not one per module or resource. `debezium.reader.maxBatchSize=2048`; this is an ingress batch bound, not an events-per-second guarantee. |
| Offset and schema history | The existing `eip-home-odoo` volume owns `/eip-home/.offsets.txt` and `/eip-home/.history.txt`. | Both files survive recreation and release switching. Missing offsets after prior consumption are a propagation gap; neither build, rollback nor diagnosis may reset them. |
| Durable ingress | The source-built OpenMRS EIP watcher at pinned commit `403fd1b` persists each accepted CDC record in `debezium_event_queue` in the pair's management database before application processing. | The reader selects at most 1,000 rows ordered by creation and ID every one second and processes them sequentially. Effective throughput is the slowest complete downstream transaction, never the 1,000-row fetch size. |
| Fulfillment dispatch | One `direct:clinical-fulfillment-db-event` route classifies the two tables inside the existing route JAR. Every other watched table is left for the existing FHIR destinations. The child route deliberately has no local Camel error handler: failures propagate to the source-built watcher's `watcherErrorHandler`, which is the sole owner that persists the original event in `sender_retry_queue`. | No second route service, consumer, management database, queue or parallel processor. Per-event dispatch is synchronous and sequential. A child handler must never acknowledge, swallow or delete a failed event before the watcher has durably transferred it to the retry queue. |
| Medication hydration | For `medication_dispense`, the route uses the persistent CDC identity to read the one current canonical `MedicationDispense` through the existing authenticated OpenMRS FHIR client. The event UUID must equal the resource UUID and numeric FHIR `meta.versionId` is the source version. The quantity unit's concept UUID is read from the native OpenMRS REST `medicationdispense` record, exactly as the MedicationRequest processor reads its order: FHIR2 codes a mapped unit such as "Each" as its SNOMED or RxNorm code, not the concept UUID (HIS-0020-D-229). | A missing resource or malformed identity/version throws into the retained retry path. Hydrating a newer committed state is safe because Odoo performs the final numeric version gate. The processor deliberately does not depend on CDC `currentState`: the inherited retry table persists identity and operation but not the transient row-state map, so such a dependency would fail forever after restart. |
| Supply hydration | For `medical_supply_dispense`, the route uses the existing authenticated REST client to read `medicalsupplydispense/{uuid}` and requires the returned UUID and non-negative Hibernate `revision`. | Retry also rehydrates solely from persistent event identity; it cannot depend on the transient CDC row-state map. A newer revision is safe under the same Odoo version gate. Response bodies and clinical detail are not logged on HTTP failure. |
| Canonical mapper | Both processors validate resource, patient, visit, request, location and UOM UUIDs; normalize cumulative desired quantity; compute one SHA-256 digest over every effectful scalar; and create the exact snake-case payload. | Unsupported status, missing correlation, negative quantity or noncanonical identity fails before Odoo. No display-name fallback, alias or lot choice exists in the EIP. |
| Bounded cross-owner call | The existing authenticated OpenMRS FHIR and REST clients hydrate the clinical fact, and the existing authenticated `OdooClient` calls only `stock.picking.srx_apply_clinical_fulfillment(payload)` over internal XML-RPC. All three use one canonical policy: 10,000 ms to connect and 30,000 ms for the request/reply. | Calls are synchronous and remain sequential. A timeout, network, authentication, server failure or correctable business failure enters `sender_retry_queue`; this Odoo pair polls after 30 seconds and every 30 seconds thereafter, ordered and sequential. An unmapped immutable fulfillment location or UOM instead receives Odoo's persistent terminal disposition and is acknowledged, because no later source version can change that immutable lineage. Bounded duration and cadence prevent one dead socket from creating concurrent downstream work while avoiding a multi-minute correction delay; they do not increase concurrency or prove capacity. |
| Retry and backpressure | The inherited retry row retains route, event table/primary key/identifier/operation/snapshot, exception class/message, attempt count and timestamps; it does not retain the transient CDC previous/current-state maps. Older failures for one entity/route prevent later update/delete events from overtaking them. | Every retryable processor must therefore rehydrate from its owning application or use a separately persistent source version. The 30-second fixed delay is one sequential pass, not immediate redelivery or parallel fan-out. The inherited retry query is not paged and has no terminal-attempt threshold. Queue growth and oldest age are operational backpressure signals; rows and offsets are never manually deleted to make a release look healthy. |
| Odoo atomic owner | Odoo advisory-locks the fulfillment resource, resolves and row-locks the exact correlated sale-order line, validates exact correlation/UOM/location, resolves the dispensed item from `orderable_uuid` (`init.<OpenMRS drug or supply concept UUID>`) and applies only the current-resource delta of that product under the aggregate requested-quantity cap (HIS-0020-D-229). | Different resources may serialize on the shared line; same resource always serializes. A correctable condition — insufficient usable stock, a dispense unit that is not the product's unit, an unmapped dispensed item, a second product on one request, or more than prescribed — rolls back its stock and line effects, records the version's event as `blocked` with that reason and returns `blocked`; the EIP retries it. Once the exact line exists, a missing immutable location/UOM mapping persists only a non-effectful poisoned event; mapping-integrity failures still raise and retry because they indicate repairable authoritative configuration corruption. |
| Native stock effect | Odoo selects usable tracked quants by FEFO, validates one native outgoing picking for a positive delta and exact lot/source-linked return moves for a negative delta. While the request's one charge line has no stock move, a substitution retargets it to the dispensed product and native Odoo recomputes its price, unit and description; once the line has moves, native Odoo fixes its product and a different dispensed product is `blocked` (`mixed-product-dispense`). | Insufficient usable stock and over-fulfillment become a visible `blocked` event (above); mapping-integrity corruption and billed-order restrictions fail atomically into retry. An absent immutable location/UOM mapping terminates as a non-effectful poison event. The EIP never writes quants, lots, valuation or accounting. |
| Duplicate, stale and poison disposition | Same version/same digest is `noop`, unless that version is `blocked`, which is attempted again and becomes `applied` in place; an older version is `noop_older`, and applying a newer version marks older blocked versions `ignored_older`; same version/different digest, changed immutable correlation, or a missing mapping for the immutable location/UOM persists a terminal non-effectful `poisoned` Odoo event and refuses later versions for that resource. | `applied`, `noop` and `noop_older` are normal acknowledgements. `blocked` is logged as a warning and thrown so the committed event stays in `sender_retry_queue`; each retry rehydrates the current dispense version, so receiving stock or correcting the dispense applies it without operator action. Pharmacist, Storekeeper and Inventory Manager read the event, its state and `blocked_reason` in the Clinical Fulfillment Events report. `poisoned` is a terminal application disposition, not a transient transport failure: Odoo retains the event and one stable non-PHI reason, the EIP logs it at error level, and it is not put into an endless retry cycle. Transient stock, ordering, transport, service and mapping-integrity failures are never reclassified as poison. |
| Readback and observation | Odoo fulfillment events, correlated sale lines, pickings, moves, lots, locations and the four clinical reports are authoritative effect readbacks. The EIP host exposes internal health, Camel and Prometheus/metric endpoints. | Container health proves only process availability. Acceptance must correlate source UUID/version/digest to Odoo event and native move, inspect both management queues plus offset/history continuity, and prove no duplicate effect across restart. |
| Cutover and release switching | The corrected 37/48 predecessor records the exact offset/binlog watermark, queue counts/oldest ages, Odoo fulfillment snapshot and active release before post-watermark scenarios. | No historical replay. Before predecessor/final switching, fence new fulfillment commits, preserve all EIP state, wait only for the known test correlations to settle, then prove identical offsets/data and no duplicate native effects after recreation. |

The configured envelope is therefore one sequential consumer with durable
backpressure, not a horizontally scaled bus. No credible finished-system event
rate, latency percentile, maximum backlog or catch-up time is yet proven. A
future capacity claim requires a VPS saturation/recovery run that drives the
intended maximum concurrent clinical workload through both resource families,
records source-to-native-move latency,
queue depth and oldest age, retries, Odoo transaction latency, CPU, memory and
database pressure, restarts the EIP with a retained backlog, and demonstrates
catch-up without gaps, reordering or duplicates. Changing batch sizes,
parallelism, poll intervals, retry policy or consumer count is architecture
work—not an ad hoc build tweak—and requires a new reviewed boundary decision.

## Canonical identities and invariants

- `srx_openmrs_patient_uuid` identifies exactly one Odoo partner.
- `srx_patient_identifier` is the one hospital identifier projection; partner
  `ref`, `comment` and arbitrary configured `x_*` fields are not identity
  aliases or supported EIP write targets.
- `srx_openmrs_visit_uuid` identifies the one retained sale order for an
  OpenMRS visit. Cancelling the last line does not authorize a duplicate order;
  a later charge reactivates that retained draftable order.
- `srx_source_resource_type` plus `srx_source_resource_uuid` identifies the one
  Odoo line created from a clinical resource. Product identity alone cannot
  identify a clinical request or line.
- `srx_source_event_id` prevents a clinical event from being applied twice.
- each fulfillment UUID/type owns one independently versioned cumulative fact;
  all current fulfillment resources for a request sum into its one native
  charge and requested-quantity cap.
- invoice preparation propagates the source identities rather than inventing a
  second financial lineage.
- `stock.location.srx_openmrs_location_uuid` will identify exactly one active,
  internal, company-owned Odoo location. Names, tags and parent display names
  are not fallback identities.
- A clinical fulfillment event is identified only by
  `<resource-type>:<uuid>:<numeric-source-version>`. Same version and digest is
  a no-op, an older version is a no-op, and same version with a different
  digest is terminal poison.

Canonical FHIR resources remain the preferred cross-application contract. A
committed database event may trigger hydration when the exact upstream EIP
library lacks the resource router; that native-table trigger and the API
hydration remain together inside this named EIP boundary. Odoo model names and
XML-RPC payloads are implementation details inside the boundary.

The EIP does not copy clinical weight or date of birth into finance-owned
partner fields. A future need for those facts requires an explicit owner and
protected-boundary decision; environment-configured field aliases are not an
adapter contract.

The six configured OpenMRS locations map exactly to `PHARM/Stock`,
`WAREH/Stock` and the four named `WH/Stock/Wards/*` locations listed in the
contract. Mapping is UUID-only and fail-closed. Odoo chooses lots through
native FEFO. Clinical revisions apply auditable deltas and linked native
returns; legacy OpenMRS stock lots are never guessed or replayed.

The Odoo Initializer loads those six rows only after its standard warehouse
loader. `srx.stock.location.mapping` resolves each warehouse code and native
path, creates only missing ward descendants, stores the UUID on the native
`stock.location`, sets FEFO and refreshes the scopes owned by the four stock
roles. Both UUID and resolved native location are unique; a second UUID that
resolves to an already-bound location fails before changing either mapping.
The former loose top-level Pharmacy seed is no longer created. Removing that
seed file does not delete or relocate any retained Odoo row.

Those six are `stock` rows. The same file also declares one `ordering` row for
each active OpenMRS login location (HIS-0025-D-35): a clinic or ward where
prescribers order is not where stock is held, so the row names the `stock`
row that serves it — initially Main Pharmacy for all ten. An ordering row has
no warehouse path or native location of its own. The order-hint methods
answer price and available-to-dispense from the serving stock location while
echoing the ordering UUID; clinical dispense consumption and the stock role
scopes resolve `stock` rows only, so an unmapped or ordering-only location
still poisons a fulfillment as `immutable-location-unmapped`. A new login
location therefore needs its ordering row in the canonical
`orderingLocationMap` and the Initializer file, or its order hints report
unavailable. The four retired demo-ward stock rows remain as recorded debt.

## Native Odoo owner workflows

The six role groups have no Odoo module-category prefix, so their
`res.groups.full_name` values are exactly the canonical SSO role strings.
Billing Cashier and Finance Officer inherit the corresponding native Sales,
POS and Accounting rights. Pharmacist, Storekeeper, Inventory Manager and
Procurement Officer inherit native Inventory/Purchase rights, while
mutation-only record rules intersect those rights with role-owned location and
operation-type scopes. Stock-location reads include assigned descendants, the
hierarchy ancestors native Odoo needs to resolve them and existing mapped
clinical locations. Ancestor visibility does not add the ancestor to the role
mapping and grants no mutation or sibling-location access. Pharmacist and
Storekeeper retain read-only access to the hospital-wide clinical fulfillment
projections; that exception does not broaden mutation scope.

`srx.discount.request` applies one approved percentage to one product line on a
native draft quotation or draft customer invoice. `srx.refund.request` selects
quantities from one posted customer invoice and, after a different Finance
Officer approves it, creates one linked native draft credit note. Completion
additionally requires a linked posted payment that Odoo reports reconciled
with that credit note. Direct non-superuser hospital discount changes and
credit-note creation fail closed without the matching approval record.
Unforgeable in-process sentinels bind the mutation to its approved record; an
XML-RPC client cannot manufacture the sentinel through context. The request
state transitions themselves use the same non-client-forgeable boundary, so a
caller cannot skip submit, independent approval or completion by supplying a
boolean context flag.

Care-package allocation remains inside the same native quotation owner. The
package is one active saleable service product used only as a price anchor; it
is never added as a billable line. Billing Cashier or Finance Officer selects
it on existing clinical `sale.order.line` rows, where the native visit
pricelist supplies one frozen unit total and each line's existing
after-discount, tax-exclusive `price_subtotal` remains its sole allocation.
Before confirmation and invoice creation, the same Finance validator requires
positive allocations whose currency-rounded sum equals that frozen total and
rejects a separately billed anchor. Native invoice and reversal
`sale_line_ids` preserve the attribution, so no invoice field, package ledger,
FHIR extension or EIP payload is added.

Completed-Procedure doctor fees remain in those same native owners. OpenMRS
owns the completed Procedure, its one ServiceRequest, patient/visit/encounter,
one Practitioner performer and completion time. The existing
`eip-odoo-openmrs` route validates and forwards only those clinical facts to
`sale.order.line.srx_apply_doctor_fee(payload)`. Odoo resolves the one D85
clinical request line, provider partner and company-owned rule, account and
journal; it then posts a normal general-journal `account.move` that debits the
configured expense account and credits the doctor's native payable account.
No fee amount or accounting identifier crosses the EIP.

The provider rule is explicit `none`, fixed or percentage. Percentage uses the
existing after-discount, tax-exclusive sale-line subtotal and first invokes the
same D92 package-allocation validator. Missing provider/rule/account/journal/
timezone, a nonpositive service price or a currency mismatch remains visible
`pending` with no move; only Finance Officer can retry after correcting native
configuration. Same-version replay is idempotent, older input is ignored and a
same-version digest conflict is poisoned. A higher performer correction uses
Odoo's native `_reverse_moves` before posting the replacement accrual. Customer
invoices, payments, credit notes and refunds do not re-rate or reverse an earned
fee. Only an explicit clinical void reverses the active accrual; physical CDC
deletion is poison and never becomes a financial reversal.

Source versions are persisted as lossless decimal strings because the void
watermark is an epoch-millisecond value, then compared numerically. Historical
rows remain null and are not backfilled. The existing sale line is also the
first-admission watermark: release readback reports the earliest retained
completion without adding a configuration key or ledger. Once any admitted
completion exists, release selection rejects source older than the D93 route
boundary at canonical main commit
`da4782316409694851234dd433f5888ca279494c`, so an old EIP cannot advance
Procedure offsets without the RPC.

`srx.stock.requisition` records the request and partial approved quantities,
then creates one native internal `stock.picking`. A requester may request
replenishment from any configured hospital source into their assigned
destination, including Main Pharmacy from Main Store. A different Inventory
Manager approves, rejects or returns the request with a required decision note;
the requester may revise and resubmit a returned request. A Storekeeper creates
and validates the transfer before marking the requisition fulfilled. Execution
requires both locations and the operation type to be in the operator's scope.
The requisition is workflow metadata; the picking, moves and quants remain the
inventory truth.

The clinical fulfillment method accepts exactly these snake-case fields and no
aliases: `resource_type`, `resource_uuid`, `source_version`, `digest`,
`patient_uuid`, `visit_uuid`, `request_resource_type`,
`request_resource_uuid`, `location_uuid`, `quantity` and `uom_external_id`.
The version is a non-negative integer, the digest is lowercase SHA-256 and all
resource identities are canonical UUIDs. MedicationDispense must correlate to
MedicationRequest; MedicalSupplyDispense must correlate to SupplyRequest. The
quantity is converted through the one external-ID-resolved Odoo UOM and cannot
exceed the correlated order quantity.

FHIR MedicationDispense uses its numeric epoch-millisecond `meta.versionId`.
The release-owned OpenMRS Initializer migration changes the two
MedicationDispense audit columns to `datetime(3)` before the forward watermark;
the upstream core schema's `datetime(0)` is not a safe monotonic version because
two updates in one second collide. Because the exact upstream EIP dependency
does not implement a MedicationDispense watcher, the existing Debezium consumer
captures the core `medication_dispense` identity and operation, and the one
clinical fulfillment route hydrates the current canonical FHIR resource. It
does not rely on transient CDC row state, which the inherited persistent retry
schema does not retain. A newer resource is safe to submit because Odoo is the
final numeric version gate.
The EIP maps completed and stopped resources to their recorded cumulative
quantity and maps preparation, in-progress, on-hold, declined, cancelled and
entered-in-error to desired zero. Its patient, encounter-to-visit,
authorizing-prescription, location, quantity and unit-concept references are
mandatory and fail closed. The former route that overwrote a singular charge
line fulfillment UUID and quantity is removed.

MedicalSupplyDispense stays at its existing order-expansion model and REST
resource. A Hibernate `@Version` column provides a monotonic `bigint` revision
that REST exposes read-only. The existing pair adds only that table to its raw
watch set; each persistent retry event carries the resource identity and the
route rehydrates the current REST representation and its revision. A newer
hydrated revision is safe to submit because Odoo remains the final numeric
version gate. Physical deletion is rejected at
the supported REST owner and fails closed if observed in CDC; it is never
fabricated into a return.

Both source-version families are persisted in Odoo as canonical decimal text,
not a four-byte database integer, and are compared numerically. This preserves
FHIR epoch-millisecond values without making lexicographic ordering
authoritative. The payload digest covers source state and every effectful
scalar, including normalized quantity and the exact `init.<OpenMRS-UOM-UUID>`
external ID.

Each resource is transaction-locked, and the correlated sale-order line is row
locked so different fulfillment UUIDs cannot race one another. A resource's
new cumulative quantity is compared with its completed correlated native
issues and returns; only that resource's delta is applied, while all current
resource totals are summed against the request's retained original quantity.
Positive deltas reserve eligible FEFO quants and validate an outgoing picking
of the dispensed product. Storable drug and supply products invoice native
delivered quantity, so each charge line invoices the net of its clinical
issues and linked to-refund returns rather than the prescribed quantity
(HIS-0020-D-229). A MedicationRequest whose quantity unit is not the product's
own unit is `mapping_pending` with detail `unit_not_product_unit`; units are
never converted 1:1.
Each issue move links to the owning native sale line, so later quotation
confirmation sees the delivered quantity and cannot generate a duplicate
sale-stock delivery. Negative deltas restore the exact native lots and source
locations through moves linked by `origin_returned_move_id`, including returns
spanning multiple source bins. Same-version/same-digest and older events do
nothing; same-version/different-digest persists a terminal poison marker and
prevents later versions from applying. A post-invoice return schedules an
accounting review activity to an active Finance Officer without changing
accounting. A line carrying the pre-cutover singular fulfillment fields stops
for bounded manual reconciliation rather than entering automatic propagation.

The four clinical report actions are projections over correlated native sale
lines and pickings: Dispensing Logs, Prescribed Drugs, Fulfilled Prescriptions
and Non-Fulfilled Prescriptions. Dispensing rows expose the correlated hospital
location and product even for a return whose physical source is the customer
location. The persistent fulfillment event model stores only version, digest,
correlation and effect metadata; it is not a stock or reporting ledger.

## Odoo addons

### `srx_hospital_finance`

Extends partners, sale orders and lines, invoices and lines, payments and POS
orders. It also owns deposits and the dormant transactional outbox. The outbox
is not how the active OpenMRS/Odoo EIP operates; that EIP consumes OpenMRS
events and writes Odoo directly through XML-RPC. RC3 extends this existing
owner—not a new addon—with discount/refund approvals, location scope,
requisitions, fulfillment correlation/reports and the two bounded hint methods.

### `srx_hospital_claims`

Owns payer plans, coverage, recorded eligibility, prior authorization, claims,
appeals and remittances. The golden workflow is manual and internal. Finalizing
a validated claim stores a FHIR Claim and changes it to `ready`; finalizing an
appeal stores a FHIR CommunicationRequest. Neither operation transmits or
queues anything. Staff record adjudication and remittance outcomes in Odoo.

R2 keeps that owner and closes its cross-record validation rather than adding
an insurance service. A claim uses one exact active patient coverage and
service-date interval. Required eligibility is the latest recorded eligible or
partial result for the same coverage and OpenMRS visit. Required authorization
must be approved or partially approved, unexpired, in the claim currency and
large enough for the configured payer share. Validating a draft claim records
the plan's currency-rounded patient percentage on each line as the starting
copay; later manual adjudication remains bounded by the submitted amount. The
stored FHIR Claim includes the selected authorization as `preAuthRef` but
still creates no transport or outbox event.

The existing plan's `annual_limit` is also enforced without a balance model.
Zero means unlimited; a positive amount applies per exact coverage and
Gregorian service year. Validated/ready claims reserve claimed payer share,
while accepted/partial/paid claims consume approved amount. Denied and
cancelled claims release it. Each aggregate-changing transaction locks the
plan and coverage rows in that order and recomputes from the authoritative
claim rows, using Odoo's native bounded transaction retry on contention.

After validation, the submitted claim identity, coverage evidence, service
date, currency and submitted line facts cannot change. Existing adjudication,
denial, response and remittance facts remain mutable. This model-level boundary
keeps the stored FHIR snapshot and benefit aggregate stable; it adds no view,
route, EIP flow, counter row or reconciliation job.

### `srx_l10n_eg_ereceipt`

Owns deterministic ETA eReceipt preparation for paid Odoo POS orders. A new
receipt ends in `prepared`, retains its canonical JSON and digest, and can be
downloaded. The cron is inactive and the retained sender additionally requires
`SRX_ETA_TRANSPORT_ENABLED=true`; the golden value is false.

Odoo's `l10n_eg_edi_eta` remains the eInvoice and credit-note authority. The SRX
addon does not replace it.

## Read-only clinical surfaces

The OpenMRS ERP OMOD exposes two authenticated GET endpoints:

- `/ws/rest/v1/erp/patients/{patientUuid}/financial-summary`;
- `/ws/rest/v1/erp/visits/{visitUuid}/financial-details`.

The service authenticates to Odoo and uses `search_read` for correlated orders,
lines, invoices and claims. O3 consumes the patient endpoint and renders status
only; these two reads never create or change an Odoo record.

### O3 cashier desk (HIS-0020 D172, D218)

The clerk and cashier work entirely in O3. O3 never calls Odoo: every command
goes to the OpenMRS ERP facade, which resolves the signed-in person's Odoo user
(the `sekmet-erp` OAuth user matched by email, `OdooActor`) and conveys it to an
`srx_*` method of `srx_hospital_finance`. The method runs the native Odoo action
as that user, so Odoo's own groups, record rules and workflow checks decide.
Odoo remains the only price, charge and payment writer; O3 supplies no price.

| O3 action | ERP facade | Odoo owner and method |
|---|---|---|
| Collect cash per consultation (D172) | `POST outpatient-payments/collect-cash` | `srx.outpatient.payment.attempt` prepare, begin, finalize |
| Own cash session on a free cash desk | `/erp/cashier/session[/open|/close]` | `pos.session.srx_cashier_session_*` (native POS opening and closing) |
| Receipt of a collected consultation | `GET /erp/cashier/receipt` | `srx.outpatient.payment.attempt.srx_payment_receipt` (its POS order) |
| Discount request and decision | `/erp/cashier/discount-requests` | `srx.discount.request.srx_cashier_*` |
| Refund request and decision | `/erp/cashier/refund-requests` | `srx.refund.request.srx_cashier_*` (completion stays in Odoo) |
| Patient deposit | `/erp/cashier/deposits` | `srx.patient.deposit.srx_cashier_*` through a native customer payment |

Odoo allows one open session per POS configuration, and cash is collected only
into the collector's own open session. Each cashier therefore needs a free cash
desk (`pos.config`); the release lifecycle opens the main desk for
`hospital-admin` (D181). Card and wallet tender, insurance and copay, O3 price
or charge editing and a check-in billing form remain excluded.

RC3 retains the existing patient-orders MFE extensions and replaces their
unsafe code-only lookups with two exact POST searches:

- `ChargeItemDefinition/_search` requires `code`, `subject` and `location` and
  reads a quantity-one, product-UOM, tax-exclusive amount from the patient's
  applicable active Odoo pricelist;
- `InventoryItem/_search` requires `code` and `location` and reads usable
  on-hand minus reservations in the mapped subtree, excluding forecast,
  quarantine, scrap, transit, expired, removal-due and malformed tracked stock.

The old GET-by-code contract is rejected, not aliased. A valid zero is distinct
from unavailable. The hints never reserve or mutate. Responses are private and
`no-store`; O3 retains price for at most five minutes and availability for at
most 30 seconds, performs at most four concurrent requests, limits itself to 60
requests per minute with burst 10 and never polls.

The `fhir-odoo` source enforces these request shapes as mandatory,
single-valued canonical UUID form fields and calls only
`product.product.srx_get_patient_order_price(...)` or
`product.product.srx_get_available_to_dispense(...)`. It accepts only each
method's complete bounded DTO, including echoed canonical context, product
display, UOM name and native ID, authoritative numeric value and the Odoo
transaction time. Price additionally requires the applicable pricelist
currency, quantity basis one, `excluded-not-evaluated` tax treatment and the
native rule identity when one applies. Availability additionally requires
explicit confirmation that reservations were deducted, child locations were
included, expiration was excluded and no reservation was made. A context,
field set, type or invariant mismatch fails as an integrity conflict; the
facade never reconstructs missing fields from generic Odoo reads.

It no longer exposes the former ChargeItemDefinition or InventoryItem read by
ID, generic GET search, `standard_price` or global `qty_available` path. Its
FHIR search bundle carries the exact clinical context, computation time and
digest; numeric zero remains a match. A non-stockable orderable returns a
zero-total searchset with an explicit not-applicable search outcome instead of
being mislabeled out of stock.

The same protected read boundary gains FHIR R4 Invoice read/search over Odoo
`account.move` customer invoices and credit notes. It accepts integer `_id` or
identifier plus patient/subject, status and date filters, with a maximum page
size of 50. It exposes no write, POS receipt, public route, compatibility alias
or legacy Billing-table fallback.

That provider is implemented inside the existing `fhir-odoo` servlet. Logical
IDs are positive Odoo `account.move` integers. Search rejects a bare unbounded
request, unknown parameters, pages above 50, legacy identifier systems and
non-canonical patient/visit UUIDs. Odoo ACLs and record rules apply to both the
selected move and its selected invoice lines. Missing or partial selected
records fail closed rather than producing an incomplete invoice. The mapper
exposes the native invoice number and OpenMRS visit as typed identifiers,
represents the patient
with an identifier-only subject (never a fabricated local Patient reference),
maps draft/cancelled/issued/fully-paid status, preserves ordered product-line
identity, quantity, UOM, unit price, discount, subtotal and total, and emits
Odoo native net, tax, gross and residual totals. Free-text invoice-line
narratives are neither selected nor returned. There is no FHIR create, update
or delete handler.

All `fhir-odoo` responses, including authentication and validation failures,
set `Cache-Control: private, no-store, max-age=0` and `Pragma: no-cache`. Only a
bounded non-PHI `X-Request-ID` is reflected. Request values, invoice narratives,
credentials and upstream exception text are not logged or returned.

### Protected synchronous read propagation and capacity

This is the complete synchronous read path for the two order hints and Invoice.
It is distinct from the asynchronous EIP writer but uses the already-decided
OpenMRS FHIR Proxy to `fhir-odoo` application boundary; no browser Odoo client,
second facade or write route exists.

| Touchpoint | Canonical handling | Maximum-scale and failure handling |
|---|---|---|
| O3 caller | The owning O3 surface submits only form-encoded POST `_search`; price carries code, subject and location, availability carries code and location, and Invoice carries at least one bounded supported filter. | The client admits at most four in flight, 60 requests/minute with burst 10, uses 300-second price and 30-second availability memory, and never polls. Missing or rejected hints remain unavailable and never block the clinical order. |
| OpenMRS route and authorization | The FHIR Proxy filter is mapped only to `ChargeItemDefinition`, `InventoryItem` and `Invoice`. An authenticated caller must respectively hold `Get ChargeItemDefinition`, `Get InventoryItem` or `Get Invoice`. It rejects GET, read-by-ID, non-search and non-form compatibility shapes. It forwards only the form body: URL query parameters, such as the `_summary=data` the O3 fetch client appends to every FHIR URL, are dropped before delegation because `fhir-odoo` rejects any parameter it does not own (HIS-0025-D-35). Authentication 2.3.0 declares awareness of FHIR Proxy so its Bearer filter is loaded later and, under OpenMRS's prepend rule, executes first to establish `Context`. FHIR Proxy requires Initializer 2.12.0 so its activator validates all three release-owned privilege rows after Initializer has established them; FHIR Proxy deliberately does not require Authentication because that would invert the request filters. | `Hospital Administrator` receives all three narrow reads without receiving Odoo mutation or deprecated Billing/Stock authority. `Organizational: Doctor` receives only the price and availability reads for the order basket (HIS-0025-D-34), and `Organizational: Pharmacist` receives the same two for Dispensing (HIS-0025-D-35). `golden-test` and `hospital-admin` remain the protected distinct verification pair. Without the Authentication ordering, a valid OAuth Invoice request falls through to FHIR2 and returns unknown-resource 404. A missing Initializer dependency, privilege or noncanonical transport/admission configuration prevents module startup instead of failing only on the first live request. |
| Proxy admission | One process-wide fair admission gate permits four concurrent requests. One process-wide token bucket permits 60 requests/minute with burst 10. Request bodies are capped at 8 KiB. | Saturation returns a no-store non-PHI FHIR OperationOutcome with 429 or 503 and `Retry-After`; oversize returns 413. Rejected work never opens a downstream connection. These exact limits are source policy, not build-time tuning. |
| Proxy outbound transport | The module carries the servlet's parsed form values through the existing internal dispatch, re-encodes every key/value once, preserves repeated values and makes one downstream POST. It adds only its server-owned Basic credential, canonical content type, bounded Accept and a validated 1-64 character `X-Request-ID`. It connects within 10,000 ms and requires a response within 30,000 ms. | The encoded form remains capped at 8 KiB. Timeout/network failure becomes a no-store non-PHI 503; upstream exception text, credentials and form values are not returned or logged. The proxy never retries a synchronous read, so one browser request cannot multiply Odoo load. |
| `fhir-odoo` authentication and validation | The existing servlet authenticates the server credential against Odoo per request, clears the thread-local session before and after use, and validates the exact resource-specific search contract. Its source-built Odoo 3.3.5 client applies the same 10,000/30,000 ms bounds to authentication and every XML-RPC or JSON-RPC read. `fhir-odoo` has no Traefik router or public network attachment. | Invalid authentication, ambiguity, unbounded Invoice search, unsupported parameter and integrity failure return bounded OperationOutcome errors. Search pages above 50 are rejected. A second fair four-request gate inside `fhir-odoo` prevents timed-out proxy calls from accumulating an unbounded tail of Odoo work; excess work fails before authentication with a non-PHI 503. Startup rejects a different Odoo timeout policy. |
| Odoo read owner | Price and availability use only the two bounded `product.product` methods; Invoice selects only `out_invoice` and `out_refund` `account.move` rows and their ACL-visible lines. All use the one shared `_classic_read` RPC shape for native many-to-one display values. | Odoo ACLs and record rules remain authoritative. There is no per-relation hydration or N+1 lookup. No path reserves stock, creates an invoice, reads a POS receipt or falls back to a legacy OpenMRS table. |
| Response boundary | The proxy returns only `Cache-Control`, `Content-Type`, `Pragma` and bounded `X-Request-ID`; it strips cookies, server disclosure and every hop-by-hop or unapproved response header. | All responses are private and no-store. Acceptance correlates request ID and outcome without recording patient context, credentials, narratives or raw upstream failures. |

The configured admission and timeout envelope is not a saturation result. RC3
closure uses the single collect-all C11 verifier against one exact combined
ready release; it does not create a separate load, frontend or deployment
phase.

## Historical RC3 capability and release gate

The following counts and cutover sequence describe completed HIS-0018
acceptance. The active release manifest and component lock determine current
assembly; this section does not select a future candidate or rollback release.

The authoritative equivalence inventory is 32 outcomes: B02 and B10 require
exact-release reproval, 22 native outcomes require assembly/configuration and
proof, and B07, B08, B12, S03, S08, S11, S12 and S17 require bounded
implementation in their existing owners. All ten warehouse report outcomes
and four clinical report outcomes are mandatory. Location-filtered native Moves
History and export satisfy bin-card and stock-card behavior.

The retained predecessor had exact 37 OMODs and 48 O3 modules with replacement
behavior active and both deprecated startup flags false. D27 required four
source-assembly removals for the 35/46 final RC3 candidate. The accepted RC3
evidence proved all 32 outcomes, negative deprecated runtime checks and the
unchanged legacy-data fingerprint.

Source, tests, locks, tables and historical rows remain dormant and unchanged.
No migration, backfill, reconciliation into Odoo, deletion, reset or reseed is
authorized. Propagation started at a recorded forward watermark. Golden v2 and
the corrected 37/48 predecessor are historical cutover evidence, not standing
rollback targets for the current release. Any current rollback follows the
[release runbook](../operations/vps-build-release-deploy.md) with fulfillment
writes fenced and persistent EIP state preserved.

## External boundary

The golden configuration has no electronic payer, eligibility,
prior-authorization, remittance or ETA transport. Retained sender code is not
activation authority. Pending historical delivery records are marked
`disabled`, and no supported user action creates a new outbound event.

Any external payer or ETA connection is a new application boundary. It must be
implemented under HIS-0010 with a named counterparty contract, explicit
credentials, idempotency, response ownership, audit behavior and acceptance
environment.

## Security

Billing Cashier, Finance Officer, Pharmacist, Storekeeper, Inventory Manager and
Procurement Officer are separate ordinary managed roles. Stock mutation is
limited to assigned locations and operation types. Stock-location reads include
assigned descendants, their required hierarchy ancestors and existing mapped
clinical locations; the ancestor branch grants no mutation or unmapped sibling
visibility. Managed pharmacist and storekeeper operators may read
patient-identifiable fulfillment reports across configured hospital locations,
but that read exception grants no mutation.
Discount and refund requesters cannot approve their own requests.

The two public Odoo service methods are not ordinary-user APIs. Decision 0011
fixes one canonical Odoo application user and credential for the existing EIP,
FHIR facade and OpenMRS ERP reader. That exact `base.user_admin` identity
receives both `SRX Clinical Fulfillment Integration` and `SRX Financial Read
Facade`; no staff or SSO-projected user receives either hidden technical group.
The groups remain separate method gates, while every lookup or mutation beneath
those entrypoints is bounded by the method's canonical contract.

Accounting users manage deposits and prepared ETA receipts. The technical
outbox is restricted to system administrators. `sekmet-50` may receive hospital
administration and billing authority but must not receive Odoo module-management
or deployment authority.

Only terminal-neutral card or wallet references may be stored. PAN, CVV and
other cardholder data are prohibited.
