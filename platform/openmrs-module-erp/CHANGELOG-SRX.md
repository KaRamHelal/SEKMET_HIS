# SRX change log

## 2.2.0.0.17-SNAPSHOT — 2026-10-01

- Tests also add Queue (test scope): Order Expansion's consultation order service uses it.

## 2.2.0.0.16-SNAPSHOT — 2026-10-01

- Tests add FHIR2 (test scope): Order Expansion's Spring context registers FHIR2 ServiceRequest extension translators.

## 2.2.0.0.15-SNAPSHOT — 2026-10-01

- Drop the unused Provider Management 2.2 test dependency, whose Spring 4 XML (`ref local`) does not parse under Spring 5.

## 2.2.0.0.14-SNAPSHOT — 2026-10-01

- Drop the unused Electronic Medical Record API 1.19 dependencies; no ERP code uses them, and their two `emrOrderService` beans conflicted in the test context. A stale test that expected `sessionStatus` to refuse a person without an Odoo account is removed: HIS-0020 D222 reports `missing` instead, and the command test still requires the account.

## 2.2.0.0.13-SNAPSHOT — 2026-09-29

- Disable the inherited `maven-java-formatter-plugin` (no skip property) so builds never rewrite committed sources (HIS-0020, Director 2026-09-29); no behavior changes.

## 2026-09-26

- Advance to `2.2.0.0.12-SNAPSHOT` to consume OrderExpansion
  `1.0.1.0.13-SNAPSHOT` (HIS-0028 D11); no ERP behavior changes.

## 2026-09-25

- Advance to `2.2.0.0.11-SNAPSHOT`. The cashier session status reports
  `{"erpAccount": "missing"}` when the signed-in person has no Odoo user yet,
  because Odoo creates it at the person's first Odoo sign-in; the O3 desk then
  activates it through Odoo's SSO (HIS-0020 D222). Every other cashier command
  still requires the Odoo user.

## 2026-09-24

- Advance to `2.2.0.0.10-SNAPSHOT` and add the O3 cashier desk under
  `/rest/v1/erp/cashier` (HIS-0020 D218): the caller's cash session and the
  desks it could open, opening and closing its own session with counted cash,
  the printable receipt of a collected consultation, discount and refund
  requests with their decisions, and patient deposits. Each call conveys the
  signed-in person's Odoo user to an `srx_cashier_*` method of the existing
  Odoo finance owner, which runs the native action as that user, so Odoo's
  groups and workflow rules decide. Writes require `Collect Outpatient Cash`;
  lists and decisions require `View Patient Financial Status`. The OpenMRS to
  Odoo user mapping moves into one shared helper, `OdooActor`.

## 2026-09-23

- Advance to `2.2.0.0.9-SNAPSHOT` to consume orderexpansion
  `1.0.1.0.12-SNAPSHOT`; no ERP behavior changes.
- Advance to `2.2.0.0.8-SNAPSHOT` to consume orderexpansion
  `1.0.1.0.11-SNAPSHOT`; no ERP behavior changes.

## 2026-09-18

- Advance the source-built OMOD to downstream revision
  `2.2.0.0.7-SNAPSHOT` and add the read-only
  `GET /rest/v1/erp/outpatient-payments/status?patientUuid=` route: it derives every open
  Consultation ServiceRequest of the patient, asks Odoo `srx_payment_status` for its price and
  payment state, and returns Odoo's rows unchanged. It requires
  `View Patient Financial Status` and never creates or changes a charge.
- Advance the source-built OMOD to downstream revision
  `2.2.0.0.6-SNAPSHOT` and consume OrderExpansion `1.0.1.0.10-SNAPSHOT`; no
  ERP behavior changes.
- Advance the source-built OMOD to downstream revision
  `2.2.0.0.5-SNAPSHOT` and treat a new outpatient cash command on an already
  collected consultation as an "already paid" result: the Odoo replay reply
  carries the original attempt's command id, so the command-id echo check is
  waived for `srx_prepare_charge` only and only for `succeeded` or
  `reconciled_succeeded`; every other mismatch is still rejected.
- Advance the source-built OMOD to downstream revision
  `2.2.0.0.4-SNAPSHOT` and resolve the server-derived Odoo actor through the
  authenticated OpenMRS email stored from the same Keycloak claim as Odoo's
  `oauth_uid`, retaining exact-provider and unique-active-user checks. Align
  the existing Core compile contract with assembled `2.8.8`, consume
  OrderExpansion `1.0.1.0.9-SNAPSHOT` and retain the module-bound formatter's
  exact canonical output.
- Advance the source-built OMOD to downstream revision
  `2.2.0.0.3-SNAPSHOT` and align its OrderExpansion API consumer with
  source-built `1.0.1.0.8-SNAPSHOT`, preserving the exact Consultation payment
  contract after native encounter persistence was completed.
- Advance the source-built OMOD to downstream revision
  `2.2.0.0.2-SNAPSHOT` and align its OrderExpansion API consumer with
  source-built `1.0.1.0.7-SNAPSHOT` so outpatient payment compiles against the
  exact Consultation contract shipped in the same reactor.

## 2026-09-17

- Advance the source-built OMOD to downstream revision
  `2.2.0.0.1-SNAPSHOT` and add one authenticated cash-only outpatient command.
  The browser supplies only command and Consultation ServiceRequest UUIDs; the
  server derives clinical, company and human-actor facts and invokes D172's
  prepare/begin/finalize methods through the existing Odoo XML-RPC boundary.

## 2026-09-11

- Add the read-only `View ERP Suppliers` privilege and bounded
  `GET /ws/rest/v1/erp/partner` supplier directory. The server fixes the Odoo
  vendor domain, result fields, ordering and maximum result count; the imported
  generic partner filter endpoint remains under `Get ERP objects`.
- Register the existing ERP partner owner through the native OpenMRS service
  proxy so its broad and supplier-specific `@Authorized` methods are enforced
  consistently for every ingress.

## 2026-09-01

- Keep `erp.properties` on the native OpenMRS application-data path and remove
  the container-specific `/etc/properties` fallback.
