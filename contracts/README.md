# SEKMET HIS contracts

This is the canonical home for machine-readable project boundaries that do not
already have a more specific executable owner.

[`hospital-finance.yaml`](hospital-finance.yaml) is the canonical hospital finance
and inventory ownership contract. It fixes the 32-outcome equivalence matrix,
six ordinary roles, six UUID-only location mappings, clinical fulfillment
event/idempotency semantics, the exact O3 order-hint and FHIR Invoice reads,
all 14 report outcomes, the current executable finance assertions and the
37/48-to-35/46 de-assembly and rollback boundary. Pending target sections are
authority, not proof that their implementation is active. It also preserves
the internal-only payer/ETA transport boundary.

[`hospital-finance-inventory.json`](hospital-finance-inventory.json) carries the
additive route and model inventories for that boundary: the financial read-facade
endpoints and route descriptors, the finance model/field inventory and target
extension list, and the claims model inventory. It holds no ownership,
prohibition or transport semantics, and it is deliberately outside the protected
classification so ordinary slices can extend it. Safety comes from invariants in
`tools/check-hospital-finance-contract.py` rather than from promotion review:
every route descriptor must name Odoo as the financial writer, must not call Odoo
from the browser, must resolve through an ERP OMOD route and must declare its
Odoo model and method. An unforeseen route cannot enter the inventory without
satisfying the boundary.

[`deployment-secrets.yaml`](deployment-secrets.yaml) is the sole generated and
external deployment-secret inventory. It binds the OpenBao KV-v2 paths,
transient materialization and each native rotation owner; values never belong
in this contract. Its managed development identities are an inseparable closed
set: `golden-test` supplies the maximum technical `sekmettest` identity, while
`hospital-admin` supplies the customer/milestone `sekmet-50` identity. Every
IAM, OpenBao and release-lifecycle change must preserve and verify both; one
profile passing never substitutes for the pair. Their distinct native access
boundaries are defined by
[`sekmet-managed-access-profiles.md`](../docs/architecture/sekmet-managed-access-profiles.md).

[`ozone-protected-boundaries.yaml`](ozone-protected-boundaries.yaml) inventories
the assembled databases and persistent stores, their writers, readers and
migrators (including Liquibase), classifies protected EIP/data paths, and records explicit maintainer
authorizations required for any intentional change.
Authorization records may bind one exact task or a bounded task prefix, and
plan decision references resolve across lifecycle-bucket moves. IAM's
[`sekmet-iam/manifest.json`](sekmet-iam/manifest.json) is a semantic path index;
it stores no duplicate file, source, documentation or catalogue hashes because
the Git commit is the single content-integrity identity.

[`arabic-localization-coverage.yaml`](arabic-localization-coverage.yaml) is the
single path/provenance index for active Arabic locale domains. It points to each
application's one editable native Arabic source, the exact 48-MFE assembly,
review state and approved English exceptions. It never stores translated values
or acts as a second catalog. `tools/check-arabic-localization.py` enforces that
ownership and becomes strict-complete when the contract status is `complete`.

Current exact topology, build/source closure, network policy and test lane
metadata remain under `deploy/` and `testing/`; the golden receipt references
and hashes those owners instead of duplicating their contracts.
