<p align="center">
    <a href="https://docs.ozone-his.com/"><img src="https://raw.githubusercontent.com/ozone-his/.github/refs/heads/main/profile/ozone-logo.png" alt="Ozone" width="30%"/></a>
</p>

<h3 align="center">The Instant HIS</h3>

<p align="center">
    Welcome to Ozone's open-source repositories!
    <br/>Engage with the Ozone community and access useful resources below:
</p>

<h3 align="center">
    <a href="https://docs.ozone-his.com/">Docs</a>&nbsp;&nbsp;&nbsp;&nbsp;•&nbsp;&nbsp;&nbsp;&nbsp;<a href="https://talk.openmrs.org/c/software/ozone-his/70">Forum</a>&nbsp;&nbsp;&nbsp;&nbsp;•&nbsp;&nbsp;&nbsp;&nbsp;<a href="https://openmrs.slack.com/archives/C02PYQD5D0A">Chat Room</a>
</h3>

## SEKMET RC3 read-facade contract

This imported application remains the single internal Odoo FHIR facade. It is
not a browser-facing service and exposes no writer.

- `ChargeItemDefinition/_search` accepts only an authenticated form-encoded
  POST containing one canonical `code`, `subject` and `location` UUID. Its
  amount comes from
  `product.product.srx_get_patient_order_price(orderable, patient, location)`;
  the method must return the exact context, product display, UOM name and ID,
  amount, pricelist currency, quantity basis, tax treatment, computation time
  and optional native pricelist-rule ID in one bounded DTO. Generic product
  cost or a second product/currency lookup is not a fallback.
- `InventoryItem/_search` accepts only an authenticated form-encoded POST
  containing one canonical `code` and `location` UUID. Its quantity comes from
  `product.product.srx_get_available_to_dispense(orderable, location)`; the
  method must return its exact context, product display, UOM name and ID,
  quantity, computation time and calculation flags in one bounded DTO. Global
  quantity, forecast values and a second product lookup are not fallbacks.
- `Invoice/{id}` and bounded Invoice search read only Odoo `account.move`
  customer invoices and credit notes. The logical ID is the positive Odoo
  integer ID, the maximum page size is 50, and there is no POS receipt, legacy
  Billing-table or old Bill UUID fallback.

The old code-only GET hints are deliberately absent. All responses are private
and no-store, errors use stable non-PHI FHIR OperationOutcome codes, and the
facade never returns free-text invoice-line narratives. Runtime activation and
public OpenMRS access remain owned by the existing FHIR Proxy and exact-release
deployment gates; source presence alone does not prove either.
