# Native OpenMRS location localization

Status: accepted.

## Context

The O3 location picker renders `FHIR Location.name` directly and does not
translate location names in the browser. Upstream Reference Application location
seeds supply English names only, leaving `/login/location` and clinical location
selectors in English even when the authenticated user selects Arabic.

## Decision

Keep the canonical English name in `Location.name` and add exactly one required
native `LocationAttribute` (`1d61cab9-ebec-453f-b825-972098ab4272`) for the
Arabic display name. The Initializer `locationattributetypes` CSV defines this
attribute with `minOccurs=1` and `maxOccurs=1`, so OpenMRS's native
`LocationValidator` rejects any newly created or edited location when either the
canonical English name or the required Arabic display name is blank. Both
O3 Bed Management and LegacyUI location forms expose active location attributes,
allowing administrators to maintain both names on the same record without a
parallel translation table.

Every seeded hospital location lives in a single rectangular Initializer CSV:

- `ozone/ozone/distro/configs/openmrs/initializer_config/locations/sekmet-hospital.csv`
  (**175 locations, 22 columns**, late-ordered with `_order:1100`).

The file carries canonical English `Name` and `Description`, the required Arabic
attribute column `Attribute|1d61cab9-ebec-453f-b825-972098ab4272`, and all
required native location tags (including `Main Pharmacy` and `Main Store`).
Every row must match the exact 22-column header width so Initializer loads every
row deterministically without ragged-row indexing errors.

At the OpenMRS-to-FHIR presentation boundary, FHIR2 projects the Arabic location
attribute as `Location.name` only when the authenticated OpenMRS locale is
Arabic; English and all other locales return the canonical English
`Location.name`. Clinical concepts and OCL terms remain English. No frontend
translation map, duplicate location row, secondary CSV, alternate loader, or
canonical English rename is permitted.

## Native administration labels

Initializer owns localized metadata display through `Display:<locale>` CSV
columns and the standard `org.openmrs.<entity class>.<UUID>` message keys. The
Arabic location attribute type declares `Display:en` as `Arabic location name`
and `Display:ar` as `اسم الموقع بالعربية`. The generic LegacyUI attribute tag
and O3 forms resolve that standard metadata message and fall back to the raw
type name when no localized display is configured.

## Ownership and state analysis

- **Owner:** OpenMRS is the location system of record. `sekmet-hospital.csv` is
  the sole seeded location owner; Initializer is the loader; FHIR2 is the
  locale-sensitive API presentation adapter; O3 `LocationPicker` is the
  renderer.
- **Persistent shape:** No custom table, column, ORM mapping, or Liquibase
  changelog is added. Native `location_attribute_type` and `location_attribute`
  tables store the single required type and one UUID-bound Arabic value per
  active location. Location UUIDs, hierarchy, tags, and canonical `location.name`
  remain unchanged.
- **Writers and readers:** Initializer upserts the attribute type and seeded
  rows on startup. `LocationService.saveLocation` persists administrator edits
  atomically under `LocationValidator`. FHIR2 reads the attribute for Arabic
  locale presentation; encounters, visits, admissions, queues, appointments,
  billing, and inventory continue referencing location UUIDs and canonical
  English names.
- **Propagation:** Only locale-sensitive FHIR display output changes. No EIP,
  Odoo, SENAITE, Orthanc, or Analytics projection is altered.
- **Verification:** `tools/check-arabic-localization.py` verifies the required
  attribute type, rectangular 22-column CSV structure, presence of one Arabic
  value for every seeded UUID, and absence of Arabic text in canonical `Name`
  and `Description` columns. FHIR2 unit tests verify Arabic projection, English
  fallback, missing-value handling, and absence of write-side aliasing. Browser
  verification confirms Arabic and English parity on `/login/location`, ward
  administration, and clinical navigation.
