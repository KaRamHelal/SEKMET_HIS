# Application boundaries and data flow

The [architecture graph](system-overview.md#architecture-graph) shows these
owners and their authorized paths in one view. Exact runtime assembly remains
owned by the Compose file list and component lock.

## Ownership

| Capability | Authority | Boundary |
|---|---|---|
| Clinical record and clinical workflow | OpenMRS | O3 presents and edits through OpenMRS APIs |
| Clinical frontend | O3 | LegacyUI is administration/compatibility only |
| ERP, billing and financial truth | Odoo | O3 may display status but is not a second billing engine |
| Laboratory workflow and results | SENAITE | No alternative LIMS is retained |
| DICOM/PACS state and worklists | Orthanc | OpenMRS retains the signed Imaging Order and clinical report; the existing OpenMRS/Orthanc EIP is the only cross-application route |
| Analytics projection | Kafka/Connect, Flink and analytics PostgreSQL | Superset reads approved datasets and is the only public surface |
| Browser identity | Keycloak realm `sekmet` | Native application user records are projections of authenticated claims |

LegacyUI must remain built, packaged and loaded because O3 still hands off
authenticated system-administration and compatibility functions. It is not a
second clinical UI and must not receive parallel navigation or feature work.

The removed alternative ERP and LIMS families have no activation switches.
Orthanc is the active PACS
and DICOM authority and defaults `ENABLE_ORTHANC=true` in RC3. Its only
cross-application route is the existing `eip-openmrs-orthanc` boundary, and
OpenMRS remains clinical-record authority. These selections preserve Odoo and
SENAITE authority unless a separate product decision explicitly changes them.

## EIP boundary

The active routes share the source-built `eip-client` host and package their
boundary routes independently. Each route owns:

- one compatible `eip-commons` and Camel classpath;
- a unique Debezium consumer and server ID;
- persistent offset and schema-history state;
- canonical correlation and idempotency behavior;
- health and metrics relevant to its own route.

`eip-home-odoo` and `eip-home-senaite` contain offsets and history. Each active
route sets `DEBEZIUM_OFFSET_FILENAME=/eip-home/.offsets.txt` and
`DEBEZIUM_HISTORY_FILENAME=/eip-home/.history.txt`; relative defaults write to
the ephemeral `/eip-client` working directory and do not satisfy persistence.
Losing either file with `schema_only` snapshot mode creates a permanent
propagation gap rather than a harmless replay. Schema history must exist after
route initialization. On a proven empty database, an offset file may remain
absent until the first captured source event; after either route has established
an offset, both routes must have offset files and both offset/history pairs must
be backed up and resume together. MariaDB binlog retention must exceed the
longest supported EIP outage.

EIP code, route assembly and CDC state are protected boundaries. Database
shape, ORM/DAO mapping, readers, initializers, seed/reset owners and migrators
including Liquibase are protected with them. The required prior authorization
and propagation analysis are defined by the
[protected-boundary contract](../../contracts/ozone-protected-boundaries.yaml)
and [decision 0008](../decisions/0008-protected-eip-and-persistent-data-change-control.md).

The management event and retry tables are route-owned transport state, never a
seed/reset API. Application or deployment tooling must not delete their rows,
advance offsets across bulk source deletes, or stop owning applications while
waiting for global queue emptiness. Production recovery must preserve the event
and diagnose its table/key/correlation, age, retry/dead-letter state and
downstream idempotency. A verification command may observe queue state and fail
its evidence without changing runtime availability.

The OpenMRS/Odoo pair includes the supported SRX hospital-finance extension.
Its custom Odoo lineage fields, route behavior, internal Claims workflow and
prepared ETA receipts are defined in the
[hospital-finance architecture](hospital-finance-interoperability.md). Payer
and ETA network transports are not part of the golden boundary.

When the pair creates a SENAITE AnalysisRequest it sets SENAITE's native
`Priority`: `1` (highest) for a `stat` ServiceRequest and SENAITE's default `3`
otherwise, so emergency STAT samples are visibly prioritised in the laboratory
(HIS-0028 D11).

The OpenMRS/SENAITE Task consumer isolates each Task entry in a polled bundle.
A missing or gone referenced ServiceRequest is represented through the
existing terminal rejected-Task behavior. A transient failure on one Task is
logged and remains retryable without preventing later Task entries in that
same bundle from advancing; transport offsets and queue rows are never edited
to suppress a poison entry.

The same pair owns terminal result convergence through SENAITE's native
modified catalogue. It paginates with zero-based `b_start`, rehydrates every
AnalysisRequest and replays the complete equal-timestamp boundary. Its sibling
`/eip-home/.senaite-analysis-request.cursor` advances atomically only after a
complete timestamp group converges or is durably isolated. A missing cursor is
not an operator seed request: the first pair start scans retained current state,
adopts only uniquely matching native legacy result facts, and records the
cursor after the scan succeeds. Release readiness requires that current-state
PASS, not merely a running EIP container.

## Laboratory result presentation

SENAITE remains the central LIMS execution and result authority. The existing
OpenMRS/SENAITE pair returns the correlated native result; OpenMRS stores and
presents the clinical record through the existing patient Orders, Tests and
Attachments surfaces. The existing patient-common owner records clinician
acknowledgement as a separate exact-order clinical fact. O3 does not call
SENAITE directly, and OpenMRS does not become a second central LIMS.

HIS-0020 D190
accepted the upstream-aligned boundary: retain
`@openmrs/esm-laboratory-app` and manual OpenMRS result entry for point-of-care
testing and clinical downtime fallback. Central SENAITE results flow back to
OpenMRS through the existing EIP; manually entered OpenMRS observations are
not synchronized in reverse into SENAITE. The proposed D115/LAB-05B removal
was discarded. The current SPA assembly and component lock, not the discarded
removal plan, decide the exact packaged modules.

## Milestone propagation contract

The six accepted workflows cover:

1. portal, identity, session and four application launches;
2. patient creation and the supported customer projection (canonical UUID and
   identifier, name, phone, preferred address and active state) into Odoo, and
   the broader clinical demographics into Analytics; DOB, gender and weight
   remain outside the finance projection. The existing Odoo EIP joins all
   native FHIR given-name components with the family name and resolves Arabic
   Egypt/governorate labels to Odoo's existing country and state records;
3. laboratory order to SENAITE and Odoo, then result back to Clinical and
   Analytics;
4. medication order, revision and discontinuation into Odoo and Analytics;
5. complete Clinical activity through Connect, Flink and Superset;
6. selective cancellation/void behavior and duplicate resistance.

OpenMRS remains authoritative for the source clinical mutation. Acceptance
requires correlated identifiers and exactly one visible downstream business
state, not merely healthy containers.

The detailed workflow steps and later slices remain in the active plan,
while stable ownership and test mapping live in the
[testing strategy](../operations/testing-strategy.md).
