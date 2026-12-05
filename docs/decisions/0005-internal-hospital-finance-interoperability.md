# Internal hospital-finance interoperability

Status: accepted.

## Decision

Odoo is the sole financial and inventory system of record. OpenMRS remains the
clinical system of record, retaining clinical orders, `MedicationDispense`, and
`MedicalSupplyDispense` facts while O3 owns their clinical presentation.

The SEKMET hospital-finance subsystem spans one coordinated boundary across the
custom Odoo addons (`srx_hospital_finance`, `srx_hospital_claims`,
`srx_l10n_eg_ereceipt`), the `eip-odoo-openmrs` integration pair, the
authenticated OpenMRS FHIR Proxy to `fhir-odoo` read facade, and the owning O3
clinical widgets. Clinical-to-financial and clinical-fulfillment writes extend
`eip-odoo-openmrs` exclusively; O3 receives only bounded read-only projections
for price, availability, payment status, and invoices. No direct database
write, browser-held Odoo credential, per-MFE integration client, or parallel
financial service is permitted.

Runtime ownership by the deprecated OpenMRS Billing and Stock Management
modules is retired. The canonical OpenMRS assembly ships 35 OMODs and 46 O3
micro-frontends without those two modules or their UIs.

The supported financial scope is internal to the hospital:

- Hospital Finance, Inventory, and Claims workflows are Odoo-native and
  operated through Odoo's standard accounting, POS, and stock models.
- Claims and Appeals finalize internally to `ready` and store their FHIR R4
  representation without external network transmission.
- Egyptian ETA eReceipts are deterministically prepared and downloadable in
  Odoo without live submission.
- External payer and ETA network transports remain disabled by default until
  separately configured and authorized for a specific counterparty environment.

## Rationale

The base upstream OpenMRS–Odoo route does not carry sufficient visit,
clinical-source, fulfillment, and event identity for reliable hospital charging
and stock consumption across retries, revisions, and discontinuations. Extending
the shared Odoo models and EIP boundary preserves one auditable financial and
inventory outcome per clinical event.

Keeping the addons, EIP routes, and read facade coupled as one versioned
contract avoids schema and constraint drift. Completing Claims and eReceipt
workflows internally provides usable hospital operations without fabricating
external electronic submission when counterparty credentials and legal
transport endpoints are not provisioned.

## Consequences

- Custom Odoo model fields and service methods defined in
  `contracts/hospital-finance.yaml` are supported contracts, not incidental
  schema.
- EIP changes must be evaluated together with Odoo addon constraints and
  OpenMRS/O3 read consumers.
- Retained databases require Odoo module upgrades (`-u`) when addon manifest
  versions change; rebuilding a container image alone is insufficient.
- Clinical inventory cutover is forward-only with Odoo as opening stock truth;
  deprecated OpenMRS Billing and Stock tables are not replayed or backfilled
  into Odoo.
- Enabling a live external payer or tax-authority transport requires explicit
  configuration, credentials, and counterparty acceptance.
