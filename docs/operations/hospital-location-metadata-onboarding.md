# Hospital location metadata onboarding

## Purpose

This is the repeatable procedure for mapping a hospital's physical structure
into OpenMRS and making the correct clinical work locations selectable at O3
login. It covers facilities, departments, wards, rooms or care places,
beds/cots/stations, native Location tags, retained state, and release/browser
verification.

OpenMRS owns clinical Location identity and hierarchy. Bed Management owns beds
and their ward/room mappings. Initializer is the native declarative metadata
loader. O3 consumes these owners; it is not a separate location catalogue.

Do not use this runbook to create staff, providers, schedules, services,
financial warehouses, or external organizations. Those have separate native
owners.

## Native model and tag meanings

Every location has one stable UUID and one parent in the OpenMRS Location
hierarchy. A name is display text, never correlation identity. Use tags only
for the behavior their existing native owner requires.

| Structure | Native owner | Typical tags | Login location? |
|---|---|---|---|
| Hospital/facility root | OpenMRS Location | Existing facility tags | Only when staff genuinely work at that scope |
| Department/service unit | OpenMRS Location | Domain-specific existing tag | Usually no |
| General outpatient clinic | OpenMRS Location | `Login Location`, `Facility Location`, `Queue Location`, `Appointment Location` | Yes |
| Inpatient ward or nursery | OpenMRS Location | `Admission Location`, `Transfer Location`; nursery also `Nursery` | Yes when it is an ordinary working ward |
| Room or named care place | OpenMRS Location | `Inpatient Room`; optional `Inpatient Suite` | No |
| Bed/cot | Bed Management | Native BedType and bed-location mapping | No |
| Emergency department | OpenMRS Location | `Login Location`, `Queue Location`; never `Visit Location` | Yes |
| Dialysis unit | OpenMRS Location | `Appointment Location`; `Dialysis Unit` | Only if staff must select the unit as their working location |
| Dialysis station | OpenMRS Location | `Dialysis Station` | No |
| Laboratory or radiology department | OpenMRS Location | `Service Location` | No |

`Service Location` marks a department that fulfils clinical orders: the
clinics, emergency department, wards, dialysis unit, Main Pharmacy, Laboratory,
and Radiology. The O3 order form's service-location and specimen-collection
pickers list only these locations; never tag a room, bed place, or station
(`tools/check-seed-data.py` enforces this).

`Login Location` means that the location is eligible for the native OpenMRS/O3
session-location selector. It does not create a ward, grant privileges, assign
a bed, or make an arbitrary direct URL authoritative. The O3 ward route and its
workspaces still propagate the route-selected native Location rather than
falling back silently to the session location.

`Admission Location`, `Login Location`, and `Transfer Location` are independent
native capabilities. A ward can render beds and accept admissions while still
being absent from transfer search. Neither login visibility nor a bed-location
mapping implies transfer eligibility.

## Transfer propagation is a required onboarding chain

For every intended inpatient transfer destination:

1. map the existing Location UUID to the active `Transfer Location` tag through
   an append-only Initializer change;
2. keep the destination under the same facility ancestor as the active visit;
3. package and apply that change through the normal release lifecycle;
4. read back the exact UUID-to-tag mapping from OpenMRS; and
5. verify a real transfer from another ward in fresh O3, including the target
   bed assignment and the absence of duplicate active assignments or clinical
   encounter state.

The O3 transfer selector queries the native EMR configuration's transfer tag
and constrains results below the active visit's facility ancestor. An existing
ward name, direct route, login choice, or populated bed map is not enough. If
search is empty, inspect the tag map and ancestor hierarchy before changing
frontend code. Tag the ward or nursery Location — not its rooms, beds,
department parent, or display-name alias — and add mappings without removing
any retained administrator tags.

## Inputs fixed before editing

Prepare one reviewed inventory with these columns before editing source:

- stable UUID;
- kind: facility, department, ward, nursery, room, care place, dialysis unit,
  or station;
- local code and English/Arabic display names;
- parent UUID;
- required existing Location tags;
- bed/cot/station type UUID;
- bed number, ward UUID, optional room UUID, and display row/column;
- whether staff must select the location at login;
- whether an existing retained object already owns the identity.

Resolve collisions by UUID first, then by the existing native identifier and
parent. Never merge objects by display name alone. Do not overwrite a retained
administrator-created object merely because a seed proposes the same name.

## Source ownership

The hospital inventory lives under:

```text
ozone/ozone/distro/configs/openmrs/initializer_config/
```

Every SEKMET Location has one declarative owner:

```text
initializer_config/locations/sekmet-hospital.csv
initializer_config/locationtags/sekmet-hospital.csv
```

The locations file declares each Location's UUID, canonical English name,
description, parent (by UUID, parents before children), required Arabic-name
attribute, and one `Tag|<name>` column per tag it manages. Initializer adds a
tag on `TRUE` and removes it on `FALSE`; tags without a column are left alone.
The locationtags file owns the SEKMET-specific tags on their existing UUIDs.
Add or change a Location only here. Do not create a second loader, a
`locationtagmaps` file, or a direct database script.

Bed types and beds have their own declarative owners, loaded right after the
location domains through Bed Management's service:

```text
initializer_config/bedtypes/sekmet-hospital.csv
initializer_config/beds/sekmet-hospital.csv
```

A bed row declares its UUID, bed number, bed type, ward, optional room (a room
inside that ward), and layout row and column. A new bed starts `AVAILABLE`; a
load never changes an existing bed's status because that reflects live
occupancy. A bed's ward, room, or cell is written only when it differs, and a
moved bed leaves its old cell empty. `Void/Retire` removes a bed through Bed
Management, which refuses an occupied bed. Like every Initializer file, the
beds file re-applies only when its bytes change; it then re-declares its rows
over staff edits of the same UUIDs made in O3 **Bed allocation** (see below).

Legacy hospital Liquibase changesets that previously created locations, tags,
and beds have been retired from the changelog. On an existing database their
rows remain untouched because Liquibase never re-runs executed changesets.
`tools/check-seed-data.py` fails if any Liquibase changeset writes a bed table
and validates the ward, room, suite, station, bed, and cot inventory against
these declarative CSV files.

Current structure highlights:

- the Reference Application `Outpatient Clinic` UUID
  `44c3efb0-2583-4c80-a79e-1f756a03c0a1` remains the general outpatient work,
  queue, and appointment location;
- O3 configuration consumes the resulting native metadata and never embeds a
  replacement hospital hierarchy;
- the bed-less `Emergency Department` (`777f4cee-5f9f-4c03-be6a-024cfb62c716`)
  is a direct child of the hospital root; it owns the `Emergency Triage` and
  `Emergency Treatment` queues and is deliberately not a `Visit Location`, so
  one visit spans outpatient, emergency, and inpatient work;
- `Hemodialysis Unit` (`9ef82f51-4f01-4788-a1d4-8fc0dec31c25`) carries
  `Login Location`;
- `Main Pharmacy` (`7f65d926-57d6-4402-ae10-a5b3bcbf7986`) carries
  `Login Location`, so pharmacists sign in there and dispenses consume pharmacy
  stock;
- the session-location picker order is configuration, not metadata:
  `@openmrs/esm-login-app` `chooseLocation.locationOrder` lists the UUIDs in
  display order (see [O3 frontend architecture](../architecture/frontend-o3.md));
- the picker nests a login location beneath its parent when that parent is also
  a login location, collapsed by default, so a new clinic created under
  Outpatient Clinic appears inside that group without configuration.

For the general-outpatient baseline, verify these together:

- the general clinic is a direct child of the hospital root, a sibling of
  Inpatient Services, and the parent of the specialty clinics below;
- no bed-location mapping references it as ward or room;
- Outpatient Triage and Outpatient Consultation remain its two queue owners;
- General Medicine, Outpatient Department, and Rehabilitation appointment
  services — along with Urology, Nephrology, Physiotherapy, and Radiology
  consultations — resolve their native Location field to it; and
- weekly/provider availability remains administrator-owned retained state set
  in O3 Appointments **Clinics & schedules**; unset availability never refuses
  a booking.

### Hospital staff edits after seeding

This runbook seeds the shipped hospital structure. After seeding, hospital
staff with the Hospital Administrator role maintain wards and beds directly in
O3 Bed Management (**Wards**, **Bed allocation**, **Bed types**, **Bed tags**)
without a developer release. A ward created there is an OpenMRS Location tagged
`Admission Location`, with its bed layout, in the same tables this runbook
seeds. Staff-created and staff-edited records are hospital-owned runtime state
preserved by normal OpenMRS database backups.

Change a seeded row in configuration only when the hospital requests it:
published changesets never re-run, but a changed Initializer CSV re-applies its
rows over any staff edit of the same UUID. Login, transfer, and nursery tags
still follow this runbook.

### Specialty clinics

Ten bedless specialty clinics are children of the general Outpatient Clinic:
Internal Medicine, General Surgery, Pediatrics, Obstetrics and Gynecology,
Orthopedics, Cardiology, ENT, Ophthalmology, Dermatology, and Dental. Each
shares one stem across every layer:

| Layer | Name | Owner |
|---|---|---|
| Clinic Location, tags `Login`, `Queue`, `Appointment Location` | `<Stem> Clinic` plus its Arabic attribute | `locations/sekmet-hospital.csv` |
| Appointment speciality | `<Stem>` | `appointmentspecialities/` |
| Appointment service at the clinic | `<Stem> Consultation` plus the "Arabic service name" attribute | `appointmentservicedefinitions/specialty-services.csv` |
| Consultation concept in the Outpatient Consultation Services and Service sets | `<Stem> Consultation`, `Fully specified name:ar` | `concepts/outpatient-specialty-consultations.csv` |
| Walk-in queue at the clinic | `<Stem> Consultation` | `queues/outpatient-specialty-consultations.csv` |
| Odoo product and price, Arabic product name | `<Stem> Consultation` | Odoo `product_variant/consultations.csv` (`name:ar_001`) |
| Odoo ordering location served by Main Pharmacy | `<Stem> Clinic` | `srx.stock.location.mapping.csv` and `contracts/hospital-finance.yaml` |

A clinic never gets `Visit Location`, `Admission Location`, `Transfer
Location`, or a bed, so one visit spans clinic, laboratory, imaging, emergency,
and ward. A patient checked in to a clinic queue is billed for that clinic's
consultation through the standard consultation-billing flow.

After seeding, staff add, rename, or retire clinics and their services in O3
**Clinics & schedules**. A staff-created clinic can use an existing
consultation service for its walk-in queue; a new specialty needs its
consultation concept, Odoo product, and tariff price in configuration first.

## Append-only migration rule

Once a Liquibase changeset has executed anywhere, its body and every file read
by that changeset are immutable. This includes `loadData` CSV bytes: Liquibase
includes those resources in the changeset checksum.

Therefore:

1. Never edit a published changeset or one of its referenced CSVs to express a
   later hospital change.
2. Add a new uniquely named changeset and, when new bulk data is needed, a new
   versioned CSV referenced only by that changeset.
3. Make retained-state changes additive and idempotent. Insert missing mappings
   without deleting administrator-owned tags or changing unrelated locations.
4. Use preconditions that prove every required owner/table/native tag exists
   and that the targeted UUID set is exact.
5. Never clear `liquibasechangelog`, update its checksum, use `clearCheckSums`,
   add `validCheckSum` to excuse accidental drift, or patch the live database.
   Restore the historical bytes and append a corrected changeset.
6. A whole changeset may leave the changelog only when a native declarative
   owner already declares every fact it set, so it is retired rather than
   changed. Liquibase never re-runs or validates an executed changeset that is
   no longer listed. Delete the files that only it read.

The upstream Initializer Liquibase domain is designed for deterministic
metadata changes, and its 2.5.5+ loader uses the application-data-relative
changelog path so container paths do not create duplicate changeset identity.
See the pinned source in
`platform/openmrs-module-initializer/readme/liquibase.md`.

## Fail-closed startup

Initializer upstream defaults to `continue_on_error`: it logs a failed domain,
continues later domains, and can leave the container healthy. That behavior is
unsafe for a hospital configuration because later domains may depend on
metadata that never loaded.

SEKMET therefore sets the upstream-native property:

```text
OMRS_EXTRA_INITIALIZER_STARTUP_LOAD=fail_on_error
```

The base OpenMRS startup script maps this to:

```text
initializer.startup.load=fail_on_error
```

With this mode, an Initializer domain exception stops Initializer and dependent
modules, and the release lifecycle fails before `ready`. The OpenMRS readiness
check also reads the exact runtime property back.

Changing a retained deployment from `continue_on_error` to `fail_on_error`
does not invalidate checksum files written by an earlier permissive run.
Initializer upstream marks a configuration file processed after a caught
non-throwing file failure, so an unchanged file may be skipped even when its
database transaction did not persist. When native readback confirms that case,
do not delete the retained checksum or patch the database: replace the failed
source file with one new path containing the same stable UUID rows so the
native loader reprocesses it idempotently under fail-closed startup.

## Source-to-runtime propagation

Trace every onboarding change through the chain:

1. source under `ozone/ozone/distro/configs/openmrs/initializer_config/`;
2. Maven Ozone distro packaging under `<domain>/02_ozone-distro/<relative-file>`;
3. `runtime-artifacts` and the immutable release distro;
4. `/openmrs/distribution/openmrs_config` in the OpenMRS container;
5. startup copy to `/openmrs/data/configuration`;
6. Initializer domain execution and `liquibasechangelog` row;
7. native Location/LocationTag/Bed Management readback;
8. REST/O3 session-location visibility;
9. the actual ward/ADT browser workflow.

Initializer component packaging adds two path levels. Inspect the complete tree
or the exact expected packaged path rather than stopping at a shallow `find`.

## Verification

### Before release

- Compare every edited migration resource with the previous release. Existing
  published resources must be byte-identical.
- Run `python3 tools/check-seed-data.py` and distro-provenance checks.
- Confirm that each new changeset ID is unique, append-only, and references
  only new resources or inline values.
- Confirm that only intended work locations receive `Login Location`; rooms,
  beds, and stations must not become login choices accidentally.
- Confirm that every intended inpatient destination receives `Transfer Location`
  while departments, rooms, beds, and stations do not become transfer targets.

### After release

Read back in this order and stop at the first failed dependency:

1. exact source SHA, release ID, and lifecycle `ready`;
2. `initializer.startup.load=fail_on_error` in the runtime properties;
3. no Initializer/module startup failure in the current container;
4. the expected `liquibasechangelog` rows and execution type;
5. exact Location UUID/name/parent/retired state;
6. exact tag mappings, including the general Outpatient Clinic and the counts
   of intended login and transfer locations;
7. bed type, bed, and ward/room mapping counts;
8. native REST representation for each selectable work location;
9. fresh `sekmet-50` portal login and native O3 location selection; and
10. transfer search from one mapped ward plus one completed transfer to a
    different mapped destination, with bed and encounter readback.

## Failure classification and repair

| Symptom | Likely class | Supported response |
|---|---|---|
| Location exists but is absent from login selection | Missing/retired `Login Location` mapping or authorization | Read UUID and tag map, then append a native metadata change if absent |
| Ward exists but is absent from transfer search | Missing/retired `Transfer Location` mapping | Read the native tag map, then append an idempotent mapping change; do not bypass the O3 filter |
| Ward has `Transfer Location` but remains absent | Destination is outside the active visit's facility ancestor, retired, or runtime did not apply the change | Read the Location parent chain, retired state, runtime changeset, and REST `_tag` result before changing O3 |
| Rooms or beds appear as transfer destinations | Tag was attached below the ward/nursery owner | Remove only the erroneous additive mapping and tag the owning ward; never compensate in frontend filtering |
| New changeset is absent from `liquibasechangelog` | An earlier changeset or domain failed | Inspect the first Initializer error; do not patch the later symptom |
| Liquibase reports checksum drift | Published changeset or referenced resource changed | Restore exact historical bytes and append a new changeset |
| Later CSV reports an unresolved type/attribute | Earlier owner did not converge | Fix the earliest failed domain; treat later errors as dependent effects |
| File is present and startup passes but its stable UUID rows remain absent after an earlier permissive failure | Retained checksum was written for the failed file | Replace that source file with one new path carrying the same UUID rows; keep `fail_on_error` and never delete the retained checksum or patch SQL |
| Release is healthy despite Initializer errors | Fail-closed mode missing or unread | Correct native `fail_on_error` projection/readback before deploying |
| Source looks absent in the image | Inspection stopped above packaged component/order directories | Inspect the exact nested release and runtime paths |
| Direct ward URL shows a different ward/session location | O3 route/extension state propagation defect | Repair the Ward extension/context owner; do not add another location store |
| Repeated convergence removes an administrator tag | Seed overwrote retained state | Use additive/missing-only updates and verify retained-state preservation |

## Ordering locations need an Odoo serving stock location

Every `Login Location` where prescribers order must also be an Odoo `ordering`
row in `srx.stock.location.mapping`, naming the `stock` row that serves it.
Add it to `orderingLocationMap` in `contracts/hospital-finance.yaml` and to
`ozone/ozone/distro/configs/odoo/initializer_config/hospital_stock_location/srx.stock.location.mapping.csv`
in the same change; `tools/check-hospital-finance-contract.py` requires the two
to agree. Without it, the O3 order basket reports price and availability as
unavailable at that location. A dispensing location such as Main Pharmacy is a
`stock` row, not an ordering row, because dispense consumption resolves stock
rows only.

## Per-hospital completion checklist

- Inventory and UUID collision review completed.
- Parent hierarchy and native tags finalized before implementation.
- Login choices limited to genuine staff work locations.
- Transfer choices limited to genuine inpatient destinations.
- Every prescriber login location has its Odoo ordering row and serving stock
  location.
- Published migration inputs unchanged; all new behavior append-only.
- Distro and runtime contain the exact packaged files.
- Fail-closed Initializer mode read back.
- Every changeset and native object read back by stable identity.
- Bed/room/ward counts and mappings exact.
- Existing administrator metadata survives convergence.
- Fresh `sekmet-50` login shows the intended locations.
- Direct and session-selected ward workflows use the same native Location.
- Transfer search exposes every intended destination under the active facility,
  and one real cross-ward transfer preserves one active bed/encounter state.
- Release verification record captures source revision, release ID, readbacks,
  and any retained state notes.
