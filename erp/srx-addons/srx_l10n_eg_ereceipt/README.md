# SRX Egypt ETA eReceipt

## Supported scope

A paid Odoo POS order creates exactly one deterministic `prepared` eReceipt.
The receipt stores its canonical JSON payload and SHA-256 digest and can be
downloaded by an authorized accounting user. Preparation is part of Odoo's
internal financial record; it does not contact Egypt's Tax Authority.

Odoo's pinned `l10n_eg_edi_eta` remains the eInvoice and credit-note authority.
This addon retains an eReceipt transport implementation for future activation,
but the default deployment configuration deliberately supplies no active network
channel:

- the submission cron is inactive on fresh and upgraded databases;
- `SRX_ETA_TRANSPORT_ENABLED` defaults to `false` and fail-closes invalid values;
- prepared receipts create no transactional outbox event;
- the private sender rejects invocation while transport is disabled.

Historical submitted/valid/invalid/cancelled receipt records are preserved.
Unsent pending or retry records migrate to `prepared`, and any matching queued
transport events are retained with `disabled` state.

Named ETA environments, credentials, legal acceptance, and live submission
require separate environment-specific configuration and authorization. No
credentials or mutable remote source belong in this repository.

See `docs/architecture/hospital-finance-interoperability.md` and
`docs/operations/hospital-finance.md` for the complete lifecycle.
