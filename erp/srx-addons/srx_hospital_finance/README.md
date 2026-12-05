# SRX Hospital Finance

## Ownership and runtime position

Odoo is the sole financial writer. This addon extends Odoo's native partner,
sale, invoice, payment and point-of-sale models; it is not a separate service.
The `eip-odoo-openmrs` service reaches the extended models through Odoo's
authenticated XML-RPC API. OpenMRS and O3 receive only read-only financial and
inventory projections and never write invoices, payments, claims, stock or
deposits directly. Odoo is also the sole inventory writer; clinical
fulfillment is materialized only as native validated pickings, moves, quants
and valuation effects.

## Supplied contract

- `res.partner` carries the immutable OpenMRS patient UUID and hospital patient
  identifier.
- `sale.order` carries patient, visit and encounter lineage. One retained sale
  order owns each OpenMRS visit.
- `sale.order.line` and propagated invoice lines carry the canonical clinical
  source resource and event identity used for idempotent create, update and
  discontinue behavior.
- Care packages remain native service-product price anchors, not billable
  lines. Billing Cashier or Finance Officer allocates the selected native
  pricelist total across existing clinical sale lines through their ordinary
  after-discount subtotals; invoice and refund attribution follows Odoo's
  native sale-line lineage.
- A completed OpenMRS Procedure fulfills its one existing ServiceRequest sale
  line. The existing OpenMRS-Odoo EIP sends only completion identity,
  correlation, performer and time; Odoo resolves the provider's configured
  fixed or percentage rule and posts a native general-journal expense/payable
  entry. An explicit no-fee rule is distinct from missing configuration.
  Duplicate/older completion replay is idempotent, a higher performer correction
  uses native reversal plus a new accrual, and a clinical void reverses once.
  Physical deletion is retained as poison and ordinary invoice refunds do not
  reverse an earned doctor fee.
- `account.move`, `account.payment` and `pos.order` retain the patient/visit
  correlation needed by Odoo reporting and the read-only OpenMRS façade.
- `srx.outpatient.payment.attempt` is the clinic Collect Payment command for
  self-pay cash POS before the visit exists. It does not post a customer
  invoice; insurance/deferral invoicing is a later slice. Finalize requires a
  live cashier claim. Attempts are command-owned and company-isolated. Cash
  posts only through the actor's open POS session and an exact cash method.
  Card `confirm` does not post without a provider capture; timeout is
  `outcome_unknown` and blocks retry. The integration identity transports the
  call and cannot be the cashier of record.
- `srx_payment_status` is the read-only companion of the payment command: given Consultation
  ServiceRequest identities it returns `unpaid`, `paid`, `in_progress`, `outcome_unknown`, `billed`
  (charged outside outpatient cash, for example invoice or claim routing) or `not_ready`, with the
  price. It creates and writes nothing and is available to the integration, read-facade, cashier and
  finance identities.
- The release adopts Odoo's one native main POS configuration as the Outpatient
  Cash Desk and links it only to the company's existing exact cash method.
  After the managed `hospital-admin` identity is reconciled, every
  release lifecycle opens or reuses exactly one active session on that desk as
  the human cashier and reads the complete activation back. Payment commands
  never auto-open or borrow a POS session.
- Two more desks, "Outpatient Cash Desk 2" and "Outpatient Cash Desk 3", let
  several cashiers hold sessions at once (HIS-0020 D222). Odoo allows one open
  session per desk and one desk per cash payment method, so
  `pos.config._srx_ensure_cash_desks(main)` gives each its own native cash
  journal and cash payment method, recorded under this addon's external ids.
  The release lifecycle ensures them after activating the main desk.
- `/srx/cashier-desk` is the ERP activation return for the O3 cashier desk.
  Odoo creates a person's account at the first Odoo SSO sign-in, and the O3
  desk acts in Odoo as that account. When it has none, the desk sends the
  person here once. The authenticated route then redirects only to the O3
  cashier desk on `O3_HOSTNAME`, and never to a target taken from the
  request.
- `srx.patient.deposit` records prepayments backed by a posted native Odoo
  payment and prevents allocations above the deposited amount.
- `srx.discount.request` enforces separate approval for a product line on
  either a native draft quotation or a draft customer invoice.
  `srx.refund.request` applies the same separation to posted-invoice refunds;
  approval creates one linked native draft credit note and completion requires
  its fully paid credit note and linked, posted, reconciled payment. In-process
  sentinels make those approved mutations and request-state transitions
  unavailable to a client-supplied context value. Native invoice creation
  carries the exact approved quotation-line discount lineage forward; a manual
  patient quotation cannot bypass approval by omitting visit metadata.
- `srx.stock.location.mapping` binds the exact OpenMRS location UUIDs to native
  active Odoo locations and applies FEFO plus role-owned mutation scopes. Both
  sides of the binding are unique and can change only through that owner.
  An `ordering` row instead binds a clinical ordering location to the `stock`
  row that serves it; order price and availability read through it, dispense
  consumption never does (HIS-0025-D-35).
- `srx.stock.requisition` separates request, Inventory Manager
  approve/reject/return-for-revision decisions and Storekeeper fulfillment
  through one native internal transfer whose full approved quantity must be
  Done with no active backorder. A pharmacy request may replenish from the
  configured central store while mutation remains scoped at execution.
- `stock.picking.srx_apply_clinical_fulfillment(payload)` accepts only the
  canonical MedicationDispense/MedicalSupplyDispense payload, applies each
  fulfillment UUID as an independent versioned cumulative fact, sums partials
  against the original request cap and creates native linked returns for
  corrections. A request-line row lock serializes different fulfillment UUIDs;
  its metadata records idempotency and correlation, never stock. The payload's
  `orderable_uuid` is the dispensed drug or supply: a substitution issues that
  product and, while the line has no stock move yet, the request's one charge
  line takes it. A correctable condition
  (insufficient stock, a unit other than the product's own, an unmapped item,
  a second product on one request, more than prescribed) is recorded as a
  `blocked` event that stock roles can read and the EIP retries (HIS-0020 D229).
- Storable drugs and supplies invoice the dispensed (delivered) quantity. A
  MedicationRequest in a unit other than the product's own stays
  `mapping_pending` (`unit_not_product_unit`) instead of converting 1:1.
- `product.product.srx_get_patient_order_price(...)` and
  `product.product.srx_get_available_to_dispense(...)` are authenticated,
  read-only service methods. The price method returns only the exact mapped
  orderable, patient and location context, native product/UOM identity,
  quantity-one tax-exclusive pricelist result, currency, applied rule and one
  computation timestamp. The availability method returns only the exact
  orderable and location context, native product/UOM identity, and signed
  on-hand less reservations after child-location and expiry exclusions. It
  rejects malformed tracked/expiry stock, floors only a negative aggregate,
  preserves a valid zero and returns an explicit `non-stockable` result for a
  service or consumable. Neither method reserves, forecasts or mutates stock.
- The hidden financial-read-facade group has read-only ACLs and record rules
  for customer invoices, credit notes and their lines. It cannot read vendor
  moves or create, update or delete accounting records.
- `srx.integration.outbox` is retained infrastructure for future external
  transports. It is not used by the active OpenMRS/Odoo EIP.

The supported golden configuration has no payer or ETA network dispatcher.
Events previously queued for such a transport use the explicit `disabled`
state rather than pretending to be deliverable.

## Security and operations

The canonical ordinary groups are exactly Billing Cashier, Finance Officer,
Pharmacist, Storekeeper, Inventory Manager and Procurement Officer. Their
names have no Odoo category prefix so the existing SSO projection can match
them exactly. Stock-location reads include configured descendants, their
required hierarchy ancestors and existing mapped clinical locations; ancestor
visibility never grants mutation. Stock record rules constrain mutations to
each role's configured locations and operation types while Pharmacist and
Storekeeper retain the required hospital-wide clinical report read. Model
guards also keep correlated
clinical pickings, moves and move lines read-only for those report roles even
when a record is inside an otherwise assigned stock scope; only the hidden
clinical-fulfillment integration identity writes that propagation path.
Separate hidden groups bind the clinical-fulfillment writer and financial read
façade service identities. The read façade receives only its bounded product
methods and customer-invoice projection; an ordinary user cannot invoke either
public XML-RPC method.

Hospital Finance is available to its native hospital roles and existing Odoo
accounting users; fulfillment metadata and location configuration remain
system-only. Module upgrades must be run against retained databases when its
manifest version changes. They are schema/data migrations, not seed
operations.

Every card or wallet payment stores only a terminal-neutral external reference.
Cardholder names, PANs, CVVs and other card data must never be stored here.

See `docs/architecture/hospital-finance-interoperability.md` and
`docs/operations/hospital-finance.md` for the complete cross-component contract
and deployment procedure.
