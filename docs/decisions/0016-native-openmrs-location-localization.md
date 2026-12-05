# Native OpenMRS location localization

Date: 2026-08-30  
Status: accepted  
Authority: Project maintainers, recorded in HIS-0013 D36-D37

## Reproduced acceptance failure

A fresh system-Chrome Arabic login reached the Clinical
`/login/location` page with `lang="ar"`, RTL direction and Arabic page chrome,
but every selectable location remained English. The O3 location picker renders
`FHIR Location.name`; it does not translate those records in the browser. The
live names originate from the pinned Reference Application Demo Initializer
file
`platform/openmrs-content-referenceapplication-demo/configuration/backend_configuration/locations/locations-core_demo.csv`.

The exact pinned file, the current official OpenMRS file and every official
revision of that path were checked. None supplies Arabic location displays.
This is therefore a residual implementation-specific metadata gap, not an O3
catalog gap and not clinical terminology or OCL content.

## Decision

Keep the canonical English name in `Location.name` and add exactly one required
native `LocationAttribute` for the Arabic display name. The existing
Initializer attribute-type CSV defines that attribute with `minOccurs=1` and
`maxOccurs=1`; OpenMRS's existing `LocationValidator` therefore rejects a new
or edited location when either the canonical English name or required Arabic
name is blank. The existing LegacyUI location form already renders every active
location attribute, so both values are edited and saved on the same location
without a new administration page.

The same existing locations CSV supplies the Arabic attribute for every seeded
location, including the two stock-module built-in UUIDs for `Main Pharmacy`
and `Main Store`. Their canonical English names and native stock tags remain
unchanged. FHIR2's location presentation boundary reads the configured Arabic
attribute only when the authenticated OpenMRS locale is Arabic; English and
other locales keep the canonical English name. A one-language spelling
correction is allowed when both values remain populated; software does not
pretend it can judge semantic translation equivalence.

The Arabic values use clear Modern Standard Arabic only after shipped and
official compatible sources were exhausted. OCL terms and clinical concepts
remain English. No frontend translation map, duplicate location row, alternate
CSV, second Arabic attribute, loader, API route, alias or canonical-name rename
is permitted. The locale-sensitive FHIR projection is the explicit adapter at
the existing OpenMRS-to-FHIR boundary.

## Ownership and state analysis

- **Owner:** OpenMRS remains the location system of record. The Arabic name is
  one typed attribute of the same Location, not a catalogue or duplicate
  object. The pinned Reference Application Demo content package remains the
  sole seed owner; Initializer remains the loader; LegacyUI remains the
  administrator surface; FHIR2 remains the API presentation owner; and the
  shared O3 `LocationPicker` remains the renderer.
- **Persistent shape:** no table, column, ORM mapping or Liquibase changelog is
  added. Existing native `location_attribute_type` and `location_attribute`
  tables gain one required type and one UUID-bound value per active location.
  Location UUIDs, hierarchy, tags and canonical `location.name` stay unchanged.
- **Writers and readers:** Initializer creates the attribute type and seeded
  values. `LocationService.saveLocation` and its existing LegacyUI form write
  later administrator changes atomically on the same object. The native
  validator enforces one value. FHIR2 is the only new direct reader and O3
  continues reading only FHIR2. Encounter, visit, admission, queue,
  appointment, billing and stock references continue using location UUIDs and
  canonical English names.
- **Propagation:** only locale-sensitive display output changes. An Arabic
  authenticated FHIR request receives the required Arabic attribute as
  `Location.name`; English and unsupported locales receive the unchanged
  canonical English name. No EIP, Odoo, SENAITE or Analytics projection is
  introduced. Existing OpenMRS audit state records administrator changes.
- **Idempotency and ordering:** the attribute type loads before the location
  rows. Initializer upserts the same UUID/type/value tuples on repeated startup.
  There is no retry queue, offset, event ordering or cross-system write.
- **Retained state:** activation may let Initializer add the one attribute type
  and missing Arabic values to retained locations. No reset or Egyptian V2
  seed rerun is allowed. Existing clinical references remain valid because
  location UUIDs and canonical names do not change. Preflight and post-start
  verification must enumerate all active locations and fail on zero or multiple
  Arabic values.
- **Rollback and recovery:** deploy the compatible previous exact release
  through `deploy-release` to restore the former UI behavior, but the additive native attributes may remain inert
  in the database. If explicit data removal were ever required, it would need
  separate Director authorization; this task performs none. A failed load
  preserves retained state and stops acceptance.
- **Verification:** static coverage must bind the one required attribute type,
  one Arabic value per seeded UUID and absence of Arabic in canonical
  `Name`/`Description`. FHIR2 tests must prove Arabic selection, English
  fallback, missing-value failure and no write-side aliasing. VPS verification
  must prove retained completeness and the built runtime. Fresh system Chrome
  must prove Arabic labels and English parity on `/login/location`, then select
  the same UUID and reach `/home`. A browser administration check must prove
  both fields appear and a missing Arabic value is rejected.

## Native content delivery and retained completeness

The first retained-state activation proved that exact Arabic sources in the
Maven input are insufficient evidence: the Reference Application distro SDK
assembled a cached same-version content ZIP because `distro.properties` did
not create reactor dependency edges to the two existing content producers.
The distro consumer therefore declares `org.openmrs.content:referenceapplication`
and `org.openmrs.content:referenceapplication-demo` as provided ZIP
dependencies. This changes reactor ordering only; it adds no content package,
loader or repository lookup.

The existing provenance verifier now binds applicable in-tree backend content
bytes to each source-built producer ZIP, the Reference Application distro ZIP
and the ordered final Ozone Initializer tree. The existing static fixture proves
the complete content chain and rejects stale final content. The sole locations
CSV contains 61 built-in rows: the original 59 plus the stock module's existing
`Main Pharmacy` and `Main Store` UUIDs. Initializer upserts those same objects
after the stock migration and preserves their native tags. No reset, reseed,
direct database write or parallel Arabic catalogue is permitted.

The two stock-tag headers make the native file 27 columns wide. Every original
row therefore retains two explicit empty trailing cells; omitting them makes
Initializer 2.12.0 index past the shorter row and reject it. The existing
Arabic guard reads raw CSV rows and fails unless every row matches the header
width before mapping any values. This corrects delivery of the same values and
does not create another loader or retained-state writer.

## Native administration label

Initializer already owns localized metadata display through `Display:<locale>`
CSV columns and the standard `org.openmrs.<entity class>.<UUID>` message. The
Arabic Location attribute type uses that same owner: `Display:en` is
`Arabic location name` and `Display:ar` is `اسم الموقع بالعربية`. The existing
generic LegacyUI attribute tag resolves the standard message and falls back to
the canonical raw type name when metadata has no localized display. This keeps
one attribute type, one form, one loader and one localization source; a
Location-specific label map or second catalogue is prohibited.

## Protected authorization

`HIS-0013-PCA-003` authorizes only task
`HIS-0013-OPENMRS-NATIVE-LOCATION-LOCALIZATION` to implement this decision in
the existing owner and bounded verification/documentation paths. The
authorization must reach trusted `main` before that task starts. It authorizes
only the additive native attribute type/values and bounded FHIR presentation
adapter described above. It authorizes no schema change, reset, Egyptian V2
seed, concept translation, duplicate location, frontend mapping or new
localization owner.

`HIS-0013-PCA-004` separately authorizes only task
`HIS-0013-OPENMRS-LOCATION-ADMIN-LABEL` to add those two native display values,
make the existing generic LegacyUI tag consume Initializer's standard metadata
message, and bind the behavior in the existing Arabic guard and documentation.
It must reach trusted `main` before implementation. It authorizes no new form,
catalogue, loader, attribute type, mapping, route, adapter, schema change or
localization owner.

`HIS-0013-PCA-005` separately authorizes only task
`HIS-0013-OPENMRS-LOCATION-CONTENT-PROVENANCE-REPAIR` to add the two native
content ZIP dependency edges, extend the existing provenance verifier and
fixture, add the two existing stock-module UUIDs to the same locations CSV and
bind all 61 rows in the existing Arabic guard and documentation. It authorizes
no new content package, location, attribute type, loader, schema, migration,
route, database write, reset or reseed.

`HIS-0013-PCA-007` separately authorizes only task
`HIS-0013-OPENMRS-LOCATION-CSV-RECTANGULARITY` to append the two absent empty
stock-tag cells to each of the 59 existing rows in that same CSV and make the
existing Arabic guard reject ragged rows. It changes no Location value or
identity and authorizes no loader, schema, migration, direct database write,
reset or reseed. Initializer remains the sole retained-state writer.

## Later amendment: one SEKMET location owner (HIS-0027-D-6)

On 2026-09-28 every seeded Location was moved out of the
Reference Application demo `locations-core_demo.csv` into one SEKMET
Initializer file,
`ozone/ozone/distro/configs/openmrs/initializer_config/locations/sekmet-hospital.csv`,
and deleted the demo file. The decision above is otherwise unchanged: the same
Location UUIDs, canonical English names, required Arabic attribute, FHIR2
projection and LegacyUI form apply, and the Arabic guard now binds the new file
as the one Arabic-value source.
