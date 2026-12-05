# Supported product and application boundaries

Status: accepted.

## Decision

SEKMET HIS runs one OpenMRS/Ozone clinical platform with O3 as its primary
clinical UI. LegacyUI remains built and loaded only for authenticated
administration and compatibility handoff.

Odoo is the sole ERP. SENAITE is the sole clinical LIMS. Orthanc is the sole
PACS/DICOM server. Superset is the sole public Analytics surface.
Cross-application behavior uses the Ozone EIP route owned by the relevant
application pair: OpenMRS–Odoo, OpenMRS–SENAITE, and OpenMRS–Orthanc.

Orthanc is source-retained, reproducibly buildable, and enabled by default
(`ENABLE_ORTHANC=false` remains a supported opt-out switch). ERPNext and
OpenELIS are not part of the repository, build graph, or runtime topology; any
future alternative ERP or LIMS requires a new recorded decision and freshly
sourced inputs.

Bahmni is excluded from every active import manifest, reactor, build context,
application graph, release artifact, and runtime mount. Appointments,
Teleconsultation, Bed Management, and OAuth2 Login are adopted platform owners
under `platform/`, regardless of upstream Maven group or Java package names.

## Consequences

- A backend module does not authorize another UI or integration path.
- O3 presentation does not become an ERP, LIMS, PACS, or analytics system of
  record.
- Orthanc opt-out requires an explicit deployment switch and separate
  verification; repository presence alone is not activation evidence.
- `openmrs-dbsync` and parallel cross-application routes are not part of the
  supported topology.
- Future cross-application work extends the shared EIP host and pair boundary,
  preserving CDC state, idempotency, correlation, health, and metrics.
