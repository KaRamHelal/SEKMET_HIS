# Supported product and application boundaries

Status: accepted. Consolidates current decisions D3-D5, D20, D23, D35, D38,
D44 and D45 after applying later superseding decisions.

## Decision

SRX HIS runs one OpenMRS/Ozone clinical platform with O3 as its primary clinical
UI. LegacyUI remains built and loaded only for authenticated administration and
compatibility handoff.

Odoo is the sole current ERP. SENAITE is the sole current clinical LIMS.
Superset is the sole public Analytics surface. Cross-application behavior uses
the Ozone EIP route owned by the relevant application pair.

Orthanc is source-retained and reproducibly buildable. ERPNext and OpenELIS
were removed by HIS-0023; their source, pins, images, activation switches and
current contracts are not retained. Any future alternative ERP or LIMS requires
a new recorded decision and freshly sourced inputs.

Bahmni is excluded from every active import manifest, reactor, build context,
application graph, release artifact, and runtime mount.
Appointments, Teleconsultation, Bed Management and OAuth2 Login are adopted
platform owners under `platform/`, regardless of upstream group or package
names. The dormant Bahmni EIP/configuration bundle is donor material, while the
OpenMRS-Odoo, OpenMRS-SENAITE and OpenMRS-Orthanc EIP pairs remain active.

## Consequences

- A backend module does not authorize another UI or integration path.
- O3 presentation does not become an ERP, LIMS or analytics system of record.
- Orthanc opt-out requires an explicit switch and separate
  acceptance; repository presence is not activation evidence.
- `openmrs-dbsync`, the Bahmni donor root and parallel application routes are
  not part of the supported topology.
- Future cross-application work extends the shared EIP host and pair boundary,
  preserving CDC state, idempotency, correlation, health and metrics.
