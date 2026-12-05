# Internal hospital-finance interoperability

Status: accepted on 2026-08-26; extended for RC3 by HIS-0018 decisions D9-D13
on 2026-09-02.

## Decision

The SRX hospital-finance implementation is retained as part of the golden
configuration. It is one end-to-end extension across Odoo addons, the existing
OpenMRS/Odoo EIP, the OpenMRS ERP read façade and the owning O3 billing-status
MFE.

Odoo remains the sole financial writer. OpenMRS remains clinical authority.
Clinical-to-financial writes extend `eip-odoo-openmrs`; O3 receives only a
read-only projection. No direct database write, per-MFE integration client or
parallel financial service is introduced.

The supported golden scope is internal:

- Hospital Finance and Claims workflows are Odoo-native and manually operated.
- Claims and Appeals finalize to `ready` and store FHIR without transmission.
- ETA eReceipts are prepared and downloadable but not submitted.
- Payer and ETA transports are disabled and deferred to HIS-0010.

## Rationale

The imported Ozone route did not retain enough visit, clinical-source,
fulfilment and event identity for reliable hospital charging across retries,
revisions and discontinuations. The custom fields and EIP behavior are required
to preserve one financial outcome for one clinical event.

Earlier rollback analysis also showed that reverting only the EIP or only the
addons would leave incompatible contracts: the EIP reads/writes the custom
fields while addon constraints enforce their invariants. Retaining and
documenting the subsystem as one boundary is safer than a partial rollback.

The existing Claims outbox had no dispatcher, and ETA credentials were not
deployed. Calling either electronically operational would be false. Internal
completion preserves useful hospital workflows without inventing a generic
payer adapter or making legal external calls during golden acceptance.

## Consequences

- The custom Odoo model fields are supported contracts, not incidental schema.
- EIP changes must be evaluated against addon constraints and O3/OpenMRS read
  consumers in one batch.
- Module upgrades are required for retained databases; rebuilding an image is
  insufficient.
- External transport source may remain retained but cannot execute in golden.
- A named external counterparty requires the separate recorded boundary and
  acceptance work in HIS-0010.

## RC3 finance and inventory extension

HIS-0018 makes Odoo the sole financial and inventory authority. OpenMRS keeps
clinical orders, MedicationDispense and MedicalSupplyDispense facts; O3 keeps
their clinical presentation. The existing `eip-odoo-openmrs` pair is the only
automatic writer into Odoo, and the existing FHIR Proxy to `fhir-odoo` path is
the only O3-to-Odoo synchronous read boundary.

This extension supersedes runtime ownership by OpenMRS Billing and Stock
Management, but does not authorize premature removal. The complete 32-outcome
matrix in `contracts/hospital-finance.yaml` must first be active and proven on
one corrected exact 37-OMOD/48-O3 predecessor while the deprecated components
have no accessible route, writer or grant. Final assembly then removes exactly
the two OMODs and their two MFEs to produce exact 35/46.

Legacy source, tests, locks, tables and historical rows remain dormant and
unchanged. No migration, backfill, reconciliation into Odoo, deletion, reset or
reseed is authorized. Golden v2 is not a rollback target; only the exact
compatible corrected 37/48 predecessor may protect this de-assembly.
