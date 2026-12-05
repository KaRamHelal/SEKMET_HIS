# SEKMET HIS contracts

This is the canonical home for machine-readable project boundaries that do not
already have a more specific executable owner.

[`hospital-finance.yaml`](hospital-finance.yaml) is the canonical hospital finance
and inventory ownership contract. It fixes the 32-outcome equivalence matrix,
six ordinary roles, six UUID-only location mappings, clinical fulfillment
event/idempotency semantics, the exact O3 order-hint and FHIR Invoice reads,
all 14 report outcomes, the current executable finance assertions, and the
hospital-finance module de-assembly and rollback boundary. It also preserves
the internal-only payer and ETA transport boundary.

[`hospital-finance-inventory.json`](hospital-finance-inventory.json) carries the
additive route and model inventories for that boundary: the financial read-facade
endpoints and route descriptors, the finance model/field inventory and target
extension list, and the claims model inventory. Safety comes from invariants in
`tools/check-hospital-finance-contract.py`: every route descriptor must name
Odoo as the financial writer, must not call Odoo from the browser, must resolve
through an ERP OMOD route, and must declare its Odoo model and method. An
unforeseen route cannot enter the inventory without satisfying the boundary.

[`deployment-secrets.yaml`](deployment-secrets.yaml) is the sole generated and
external deployment-secret inventory. It binds the OpenBao KV-v2 paths,
transient materialization, and each native rotation owner; secret values never
belong in this contract. Its managed identities are an inseparable pair:
`golden-test` supplies the technical diagnostic `sekmettest` identity, while
`hospital-admin` supplies the hospital administrator `sekmet-50` identity.
Every IAM, OpenBao, and release-lifecycle change must preserve and verify both.
Their distinct native access boundaries are defined in
[`sekmet-managed-access-profiles.md`](../docs/architecture/sekmet-managed-access-profiles.md).

[`ozone-protected-boundaries.yaml`](ozone-protected-boundaries.yaml) inventories
the assembled databases and persistent stores, their writers, readers, and
migrators (including Liquibase), and classifies protected EIP/data paths that
require careful maintainer review when modified.

[`sekmet-iam/manifest.json`](sekmet-iam/manifest.json) is IAM's semantic path
index; it stores no duplicate file, source, documentation, or catalogue hashes
because the Git commit is the single content-integrity identity.

[`arabic-localization-coverage.yaml`](arabic-localization-coverage.yaml) is the
single path/provenance index for active Arabic locale domains. It points to each
application's one editable native Arabic source, the exact 46-MFE assembly,
review state, and approved English exceptions. It never stores translated values
or acts as a second catalog. `tools/check-arabic-localization.py` enforces that
ownership and becomes strict-complete when the contract status is `complete`.

[`fhir-clinical-exchange-capability.json`](fhir-clinical-exchange-capability.json)
pins the normalized FHIR R4 `CapabilityStatement` surface (resources,
interactions, search parameters, includes, reverse includes, and operations)
published by the SEKMET clinical exchange boundary and verified by the
[HL7 FHIR Validator diagnostic](../docs/operations/fhir-validator.md).

Current exact topology, build/source closure, network policy, and test lane
metadata remain under `deploy/` and `testing/`.
