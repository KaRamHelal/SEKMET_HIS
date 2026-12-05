# Bounded fhir-odoo relation-shape repair

Date: 2026-09-07  
Status: accepted  
Authority: Project maintainers — repair of the concentrated Odoo
FHIR defect and every disclosed existing test failure before publication

## Decision

Authorize `HIS-0005-RELATION-SHAPE` and `HIS-0005-TEST-HARNESS` to repair the
existing `fhir-odoo` boundary in place. Production scope is limited to mapping
Odoo's `create_uid` and `write_uid` many-to-one values through the existing
`OdooUtils.relationId()` utility in `ProductService` and `ExtIdService`.

The companion harness task may change only existing tests and test dependencies
needed to run the complete mapper, `odoo-java-api` and FHIR facade reactor
without failures or skips. It must not change Odoo client production behavior.
No EIP route, application pair, database owner, API, adapter, alias or parallel
synchronization path is authorized.

## Protected-boundary analysis

### Ownership

Odoo remains the system of record for products, inventory and finance.
`fhir-odoo` remains the sole bounded FHIR projection for its supported Odoo
resources, and the existing `odoo-java-client` remains its transport library.
The proposed state changes no owner.

### Persistent state and database shape

The repair changes no database, schema, model, table, migration, offset, queue,
cache or stored record. It interprets the Odoo 17 XML-RPC representation already
returned for two native many-to-one audit fields. There is no initialization,
reconciliation, seed, reset, Liquibase or other migration consequence.

### Writers, readers and consumers

The repaired path is read-only. Odoo is the writer. `ProductService` reads
product rows and `ExtIdService` reads external identifiers; `fhir-odoo` maps
them to the existing FHIR Medication projection. Existing downstream consumers
are the scheduled Odoo-to-OpenMRS catalogue synchronizer and the authenticated
OpenMRS FHIR Proxy path used by clinical projections. No CDC consumer or public
route changes.

### Propagation and failure behavior

The unchanged flow is Odoo XML-RPC response to `odoo-java-client`, then the two
existing service mappers, then the current FHIR resource provider and existing
consumers. Before repair, the first relation array caused an HTTP 500 and
prevented the Medication Bundle from reaching consumers; `ExtIdService`
contained the same next-path cast. After repair, both scalar and relation forms
yield the canonical integer relation ID.

The mapping is stateless, deterministic and idempotent. It adds no ordering,
retry, correlation or offset mechanism. Existing caller retries and the
catalogue synchronizer's schedule remain unchanged. Empty-result behavior is
unchanged.

### Retained state, rollback and recovery

No retained-state conversion is needed. Rolling back to the preceding image
restores the HTTP 500 defect but cannot corrupt state because the affected path
does not write. Recovery is deployment of an exact-source release through the
existing canonical lifecycle; no manual data repair is authorized or needed.

### Verification and acceptance

The existing Product and ExtId service tests must use realistic `[id, display]`
fixtures and must first fail with the exact cast against defective source. The
entire Maven reactor must then pass on the VPS with zero failures, errors or
skips. After both protected tasks reach `main`, the repository-owned release
lifecycle must build and activate the exact source, and an authenticated live
Medication search must return a Bundle without a relation-cast exception.
Retained authentication and invoice behavior must remain green.

## Authorization binding

`HIS-0005-PCA-001` in `contracts/ozone-protected-boundaries.yaml` binds this
decision to the two named `HIS-0005-` tasks and their exact path envelope. The
authorization must reach trusted `main` before either protected task is started
again. Their PRs remain maintainer-reviewed changes.
