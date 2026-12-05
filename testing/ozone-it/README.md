# Ozone Integration Tests (`testing/ozone-it`)

Maven integration test suite (`com.ozonehis:ozone-it`) retained in SEKMET HIS
for verifying cross-application Ozone EIP data flows against live or test
containers.

## Modules

- `commons` — shared test utilities and base harness
- `fhir-dataset` — synthetic FHIR clinical test datasets
- `test-infra` — container and environment orchestration helpers
- `eip-odoo-openmrs-it` — OpenMRS–Odoo integration tests
- `eip-openmrs-senaite-it` — OpenMRS–SENAITE integration tests

Derived from upstream [Ozone HIS](https://docs.ozone-his.com/) integration tests
(Mozilla Public License 2.0; see [`PROVENANCE.md`](PROVENANCE.md) and
[`LICENSE`](LICENSE)).
