# SRX Hospital Claims

## Supported scope

This addon provides Odoo-native, manually operated payer and revenue-cycle
records for UHIA, commercial and employer plans. It depends on
`srx_hospital_finance` for patient/visit lineage and financial ownership.

The supported hospital workflow is internal:

1. maintain payer plans and patient coverage;
2. record eligibility and prior-authorization requests and outcomes;
3. build and validate a claim from Odoo products and financial records;
4. finalize the claim as `ready`, storing its FHIR R4 Claim representation;
5. manually record adjudication, denial, appeal, payment and remittance data.

`ready` means internally complete and ready for a future payer-specific
transport. It does not mean that SEKMET contacted a payer. Finalizing claims or
appeals creates no network request and no outbox event. Eligibility,
authorization and remittance payloads are retained on their owning business
records when staff enter them.

Claim validation is fail-closed. The selected coverage must belong to the
claim patient, be active on the service date and use an active plan in the
claim currency. Plans configured to require eligibility need a recorded
eligible or partial result for the exact OpenMRS visit. Plans configured to
require prior authorization need an approved or partially approved,
unexpired record for the same coverage and visit whose approved amount covers
the expected payer share.

Payer and patient percentages are one complete configured split. Validating a
draft claim records the currency-rounded patient percentage on each existing
claim line as its starting copay. Manual adjudication may subsequently record
a lower approved amount, a denial or a different patient responsibility, but
approved, paid and patient amounts cannot exceed the submitted claim amount.
The internally finalized FHIR Claim retains the full submitted amount and the
selected authorization identifier. It does not transmit either record.

A zero annual plan limit means no configured cap. A positive limit is enforced
per exact patient coverage and Gregorian service year. Validated and ready
claims reserve the submitted payer share; accepted, partially approved and paid
claims consume the approved amount. Denied and cancelled claims release the
reservation. The plan and coverage rows are locked before each aggregate check
so concurrent work cannot overcommit the same benefit.

Submitted claim identity, coverage evidence, service date, currency and line
facts are frozen after validation. Adjudication, denial, response and remittance
facts remain editable through their existing workflow. This keeps the annual
aggregate and internally finalized FHIR snapshot aligned without a balance
ledger, scheduled job or payer connection.

## Bed occupancy commerce

The addon also owns the single Odoo correlation row for an OpenMRS
`BedPatientAssignment`. The existing `eip-odoo-openmrs` pair calls
`srx.bed.occupancy.srx_apply_bed_occupancy(payload)`; no browser or other
application calls it. OpenMRS remains the clinical owner, while the row freezes
the native Day service, patient pricelist, currency, daily rate and the visit's
explicit self-pay or coverage selection.

An open interval creates no zero-quantity charge. A closed interval produces
one native sale-order line using exact elapsed UTC seconds divided by 86,400.
Corrections before invoicing update that line. After invoicing, a positive
correction is exposed through the same line for an ordinary supplemental
invoice; a reduction or void requires the existing separately approved refund
request and linked credit note. The Finance reconciliation action only verifies
and converges those native records. It never creates or posts an account move.
If a confirmed but uninvoiced interval is voided, native Odoo retains the same
line at zero quantity; draft orders remove it. A locked order is changed only
through native unlock/write/relock while preserving its prior lock state.

Physical deletes are visible terminal poison, not clinical voids. Exact replay
does not duplicate a row or line, older revisions are ignored and conflicting
identity or digest is poisoned. The set-once
`srx.bed.occupancy.cutover_at` parameter clamps only pre-cutover billable
duration and is never overwritten on upgrade.

## Ownership and security

Odoo remains the system of record for every model in this addon. The addon does
not write OpenMRS, SENAITE or Analytics and does not create a parallel EIP.
Billing Administrators can manage the workflow; ordinary accounting users do
not receive claims-management authority automatically.

Electronic payer submission, eligibility queries, authorization queries, and
inbound remittance adapters are deliberately excluded from the default
deployment configuration and require separate counterparty configuration and
authorization.

See `docs/architecture/hospital-finance-interoperability.md` and
`docs/operations/hospital-finance.md` for lifecycle and upgrade details.
