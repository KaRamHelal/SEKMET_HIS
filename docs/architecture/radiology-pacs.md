# Radiology and PACS architecture

## Authority and supported shape

Orthanc is the sole PACS and DICOM system of record. OpenMRS owns the clinical
record and attachment observations; `eip-openmrs-orthanc` is their sole
integration boundary. Orthanc Explorer 2, branded **SEKMET Radiology**, is the
public PACS surface. No viewer, browser component or O3 page owns imaging data
or writes directly across that boundary.

Orthanc is enabled by default. `ENABLE_ORTHANC=false` remains a supported
non-acceptance deployment selection; it deprojects Orthanc, its internal auth
service and its EIP without deleting named persistent volumes. It does not
create a second deployment shape.

```text
browser -> Cloudflare/TLS proxy -> Orthanc :8042 -> SQLite + DICOM objects
                                  |       |
                                  |       +-> native plugins and viewers
                                  +-> internal auth service -> Keycloak

OpenMRS ServiceRequest -> eip-openmrs-orthanc -> Orthanc Worklist
Orthanc changes       -> eip-openmrs-orthanc -> OpenMRS Attachment Obs
```

The proxy is the only public ingress. The auth service, EIP, databases and
retained volumes remain internal to the canonical Ozone Compose project.

## Active component family

All retained native plugins are built from pinned in-tree source and load one
shared `libOrthancFramework.so.1.13.0` ABI.

| Component | Locked version | Role |
| --- | --- | --- |
| Orthanc / Framework | 1.13.0 | DICOM server, REST API, SQLite index and object storage |
| Orthanc auth service | 26.8.1 | Keycloak-backed authorization companion |
| Authorization | 0.12.0 | Protects REST, DICOMweb and viewer resources |
| DICOMweb | 1.24 | QIDO-RS, WADO-RS and STOW-RS boundary |
| Explorer 2 | 1.15.0 | SEKMET Radiology browser and viewer launcher |
| GDCM | 1.8 | DICOM decoding support |
| Neuro | 1.1 | NIfTI conversion/download |
| Stone Web Viewer | 3.0 + `e27c6103f9c0` | Diagnostic web viewer |
| OHIF plugin / viewer | 1.8 / 3.13.10 | DICOM and specialist viewer modes |
| WSI | 4.0 (annotations and measurements enabled, not saved by default: `PersistentAnnotations` false; no per-user attribution under SEKMET authorization) | Whole-slide imaging routes and viewer |
| STL / Online3DViewer / three.js | 1.4 / 0.18.0 / r186 (Nexus and 3DHOP not built) | DICOM-to-STL extraction and rendering |
| VolView plugin / viewer | 1.3 / 4.5.1 | Authenticated volume archive rendering |
| Worklists | 0.9.2 | REST-managed DICOM modality worklists stored in Orthanc's native database |

### Native library stack (HIS-0032)

The runtime and build images use one pinned Debian 13 trixie base. Every
Orthanc process (server, framework and every plugin) links one system stack:
DCMTK 3.6.9, OpenSSL 3.5, curl 8.14, CivetWeb 1.16, GDCM 3.0.24, OpenJPEG 2.5,
NIfTI 3.0 and Boost 1.83. No bundled DCMTK, OpenSSL, curl, CivetWeb, codec or
Protocol Buffers copy is built, and the removed static selectors fail closed.
GDCM decodes only JPEG 2000, HTJ2K and RLE: DCMTK's private CharLS and the
system CharLS export the same C symbols, so JPEG-LS stays with DCMTK.
Stone's browser-side WebAssembly build uses emsdk 6.0.10 with the same DCMTK
3.6.9 and current upstream library releases. The auth service runs on the same
base with one CPython (3.13), Debian's `cryptography` and one HTTP client.
`orthanc.json` is the only configuration owner: the image ships no
environment-driven configuration generator, and `DatabaseServerIdentifier` is
stable across recreates. WSI annotation and measurement tools are available;
they live only for the viewer session unless `WholeSlideImaging.PersistentAnnotations`
is set (an SRX runtime switch over upstream's compile-time choice). Their
`/wsi/api/*` calls are allowed to users with `view` through `ExtraPermissions`. The native O3 imaging worklist uses modality `CT`
(`EIP_IMAGING_MODALITY`, `deploy/golden.env`).

The executable source of truth for versions, commits, licences and imports is
`deploy/application-component-lock.json`. Build inputs and targets are owned
by `deploy/stack-contract.json` and `deploy/build/docker-bake.hcl`. The runtime
image must contain exactly these eleven native plugins: Authorization,
DICOMweb, Explorer 2, GDCM, Neuro, OHIF, STL, VolView, WSI, Worklists and Stone
Web Viewer. Worklists is built from exact upstream commit
`631eba1590e20959ebc2ea82d696373e0e72af09` against the same shipped Orthanc
1.13 shared framework; it does not embed a second ABI. The retained 0.9.2
source carries current upstream's version-gated `ElapsedTimer` namespace
compatibility. Its fallback uses the framework's native `Encoding_Latin1` enum
directly because the bundled framework's private preprocessor definition is
not exported by the installed shared library. Neither compatibility edge
changes the plugin's configuration or runtime behavior.

## Identity and authorization

The browser authenticates against the shared SEKMET Keycloak realm. Orthanc's
Authorization plugin delegates policy and token handling to the internal
`orthanc-auth-service`; nginx does not publish that service. Release-generated
`orthanc.json` and `permissions.json` are runtime artifacts, not independent
policy owners.

Native PACS permissions remain the existing Orthanc authorization vocabulary.
SEKMET Authority composes native roles into managed collections. Hospital
Administrator and the ordinary Radiology Technician collection both receive
the already-native `worklists` permission for operational worklist management;
the technician otherwise keeps exactly `view`, `download` and `upload` and
still cannot modify/delete studies or administer PACS settings and permissions.
The EIP machine principal continues to receive only that same existing
Radiology Technician role. The protected `golden-test` and `hospital-admin`
identities remain an inseparable release gate with their distinct purposes.

## Data and integration flow

Orthanc stores its SQLite index and DICOM objects together in the named
`orthanc-db` volume. DICOMweb is the canonical browser imaging protocol.
Viewer launch URLs and bearer-token helpers are presentation and access paths;
they do not create another imaging record.

OpenMRS owns the signed imaging request as its existing native
`ProcedureOrder`. Initializer defines one `Imaging Order` classification and
one canonical `Imaging orderables` ConvSet containing the generic `X-ray
imaging` default. Clinical concepts remain English; O3 localizes the panel label
through its existing native Arabic catalogue. The panel retains REST subtype
`procedureorder` for create, renew, revise and discontinue. This classification
alone never creates a worklist: the signed fulfillment must be internal/on-site
and pass the existing imaging pair's admission rules. External, off-site and
unavailable requests remain OpenMRS clinical requests with no fake local DICOM
work.

The shared OpenMRS EIP ServiceRequest router retains the resolved native
OrderType UUID in the internal `eipOrderTypeUuid` Camel header. The canonical
Imaging Order UUID is `80a9242f-bf45-4f7d-9654-8b7fd7412532`; no former UUID,
concept label or Java-class fallback is accepted. The SENAITE pair admits only
the native Test Order UUID before any destination effect. The existing
Attachments REST owner accepts TestOrder, ReferralOrder or an order whose
native OrderType UUID is exactly Imaging Order, so the later imaging pair can
link a returned study to its signed request without depending on the
OrderExpansion Java class or adding another upload route.

Worklists are created through the standalone plugin's native REST API and kept
in Orthanc's existing SQLite/index database. Orthanc generates a missing
StudyInstanceUID, but automatic stable-study and age deletion are disabled;
the existing OpenMRS-Orthanc EIP pair owns later exact request cancellation and
study correlation. The plugin activation does not enable the DICOM server,
publish port 4242 or invent a modality/AE title. Actual site device ingress is
configured only after the named device is approved.

`eip-openmrs-orthanc` activates the shared OpenMRS ServiceRequest watcher for
the exact Imaging Order type. An active signed internal request converges one
native Worklist whose id is the OpenMRS order UUID, `AccessionNumber` is the
sole PLAC/native order number, `PatientID` is the sole official identifier,
`RequestedProcedurePriority` is `STAT` for a STAT `ServiceRequest.priority` and
`ROUTINE` otherwise (HIS-0028 D11), and `StudyInstanceUID` is retained from
Worklists readback. External or inactive
requests converge no local worklist; malformed signed state fails closed
without guessing. Modality and optional station AET are explicit site inputs;
a blank modality performs no PUT.

The same pair polls Orthanc's bounded, unfiltered `/changes` feed every ten
seconds. It commits each native sequence to one atomic
`/eip-home/.orthanc-changes-cursor` only after the classified effect succeeds.
Missing, corrupt, server-mismatched, ahead or gapped state causes current-state
request/worklist reconciliation before the captured tail is seeded. The pair's
shared Debezium offsets/history and Orthanc cursor all remain in
`eip-home-orthanc`; no second queue, database or synchronizer exists.

A stable acquired study may create one existing Attachment Obs only when its
accession/order, official PatientID/order subject and StudyInstanceUID/worklist
all agree. The attachment is linked to the exact Imaging Order and read back
before the worklist is deleted. Replays recognize the exact attachment; one
legacy patient/study-only attachment blocks duplication without being silently
backfilled. The first returned series/instance is used only after that exact
match as a non-authoritative preview. There is no Orthanc-to-Odoo route and no
direct browser write to OpenMRS.

After acquisition, OpenMRS remains the clinical owner. The existing O3
patient-orders result workspace records one order-linked radiology narrative
Observation and one DiagnosticReport under the exact Imaging Order UUID. Draft
state is `PRELIMINARY`; finalization makes the same narrative and report
`FINAL`. The report retains the exact patient, ordering Encounter, order
concept, current Provider and exactly two results: the narrative and acquired
Attachment. Ambiguous or mismatched retained state fails closed; a final report
is immutable.

The existing patient-procedures workspace separately records actual
performance as one native EMRAPI Procedure only after a human supplies the
performer, body site and actual start/end. That Procedure is correlated by the
same Imaging Order UUID and is the only imaging completion consumed by the
unchanged shared `ProcedureRouter -> eip-odoo-openmrs` fee path. Report
authorship, finalization, attachment presence and passive review do not create
a Procedure or charge. Clinical acknowledgement remains a separate explicit
patient-common action after a final report.

The existing Analytics Kafka/Connect/Flink DSL exposes two PHI-minimized
clinical facts: one `diagnostic_report_results` row per report/result edge and
one `procedures` row per native EMRAPI Procedure. They retain only native UUID
lineage, statuses, performer, actual timing, void flags and audit times. Report
narrative, attachment caption/path, Procedure notes and patient identity are
excluded. This is an extension of the existing Analytics owner, not FHIR Data
Pipes, a dashboard, another database or an Orthanc integration route.

## Backup and recovery

The existing Restic Compose owner backs up `orthanc-db` and
`eip-home-orthanc` with the application databases. It stops the EIP before
Orthanc and resumes Orthanc before the EIP. The final D20 overlay schedules it
once daily at 04:00 `Africa/Cairo`, and the same lifecycle lock prevents a
backup from overlapping release convergence.

This coherent snapshot currently causes a short public PACS outage. It is an
open defect, not normal availability: see
[PACS-KB-001](../knownbugs/pacs-cold-backup-outage.md). Restore acceptance and
state-pair rules are defined in
[Persistent state, seeding and recovery](../operations/persistent-state-seeding-and-recovery.md).

## Build, release and verification

`deploy/srx-compose.sh build` forms an exact-source release. The lifecycle
generates the runtime artifacts, reconciles both protected identities, starts
Orthanc only after its auth service is healthy, proves authenticated native
`/studies` and `/worklists` requests, then starts the EIP last. Readiness
requires the shared watcher, completed current-state reconciliation, a
nonempty cursor and one successful changes poll, with no authorization or
database-version error. The pair retains upstream OpenMRS EIP scheduler
defaults of 30 minutes between retries and two minutes before the first retry;
these properties are required when the shared Camel watcher routes are loaded
and do not alter its persisted retry queue or Debezium/cursor state.
`deploy-release <release-id>` is the only supported way to reactivate an
existing candidate; direct low-level activation is not an operator interface.
The collective `--deployment-test` form keeps Orthanc enabled, never falls back
to a different topology, and reports the Orthanc hold, authorization preflight,
identity refresh, first start and D20 readbacks separately before the one final
verdict.

The owning verification checks are deliberately consolidated:

- `testing/check-orthanc-build-scope.py` protects the pinned family, shared
  ABI, exact eleven-plugin inventory, Worklists native persistence/deletion
  policy, unchanged DICOM ingress, Compose persistence and backup ordering;
- `tools/verify-d20-runtime.sh` proves authenticated services, routes, plugin
  inventory, EIP startup and bounded post-backup recovery; and
- `tools/verify-egypt-v2-runtime.sh` read-only classifies every retained exact
  Imaging Order's narrative, acquired Attachment, report and Procedure, then
  compares both new Analytics facts to their native source counts; and
- the existing `openmrs-orthanc-flows.spec.ts` journey proves request,
  worklist, acquisition, viewer, draft/final report, performed Procedure,
  explicit acknowledgement and exact native readback; and
- fresh system Chrome with real SEKMET login proves Explorer and the active
  Stone, OHIF, VolView, WSI and STL journeys.

These imaging lifecycle checks remain `NOT_RUN` until HIS-0020 D99 forms and
tests the one complete dependency-ordered R2 release. A source/static pass is
not runtime or EIP evidence.

The same-origin `/legal_sources#radiology-components` page is the browser owner
for component versions, licences, source links, attribution and intended-use
statements. Viewer routes and functional controls remain native; branding does
not activate dormant plugins or introduce a wrapper UI.

## Executable owners

- Active source and versions: `imaging/`, `import-manifest.csv` and
  `deploy/application-component-lock.json`.
- Build and release graph: `deploy/stack-contract.json`,
  `deploy/build/docker-bake.hcl` and `deploy/srx-compose.sh`.
- Compose services and persistence: `ozone/ozone-docker-compose/` and
  `deploy/compose/docker-compose-d20.yml`.
- Public ingress: `deploy/compose/zz-orthanc.conf.template`.
- EIP route: `integration/eip-openmrs-orthanc/`.
- Browser branding and legal disclosure: active `imaging/` owners plus the
  portal legal-source page assembled by the release.

Dormant imports, historical plans and removed plugins are provenance only and
must not be treated as active PACS capabilities.
