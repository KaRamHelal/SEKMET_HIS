[![Build Status](https://travis-ci.org/openmrs/openmrs-module-calculation.svg?branch=master)](https://travis-ci.org/openmrs/openmrs-module-calculation)

Reference Demo Data Module
==========================

Contains metadata and data required to run an instance of the reference application

## SRX downstream behavior

Version `2.6.1.0.10` preserves upstream 2.6.1 and seeds one reviewed 25-patient
Egyptian hospital cohort through the native OpenMRS patient, relationship,
visit, allergy, order and Bed Management services. The native scheduler uses
its recorded task count instead of a startup global-property race. Each chart
has a multi-part Arabic name, Egyptian residence, appropriate contact or
guardian, care location and case-specific history; SENAITE remains the only
laboratory-result author.
The existing `demo_patient` marker defines the cohort independently of other
test patients. Zero marked patients permits the one native 25-case run;
1–24 marked patients fail closed rather than producing a partial top-up.

Upstream chooses a patient's registration location with
`randomListEntry(getRootLocations(false))` and admits every inpatient to a
location literally named `Inpatient Ward`. Neither holds here. This hospital's
wards are nested under Inpatient Services, so they are not root locations and
could never be chosen, while fifty `Site N` rows imported from the Ozone
reference deployment were - which is how the seeded dataset ended up with 407
encounters at `Site 42` and 204 at the generic inpatient ward, against
nineteen at Medicine Ward and its twenty-eight beds.

`SekmetHospitalLocations` resolves the single general outpatient registration
and queue location by its native tag and checks its locked UUID. The six
profiled admissions resolve exact active wards by UUID, and the two dialysis
profiles use native station Locations. A missing or retired Location fails
generation. No patient is registered at a ward, store, imported Site or
Community Outreach for this hospital's current general-outpatient template.

## SRX downstream revision 2.6.1.0.49

Consume Initializer `2.12.0.0.47-SNAPSHOT`; no behavior changes.

Earlier SRX changes that remain in effect:

- OMOD tests run on the Servlet 4 API, declared first so that openmrs-web's transitive servlet-api 2.x no longer supplies javax.servlet (Spring 5.3's mock response calls Servlet 3+ methods); the test Hibernate configuration maps every Appointments 2.1.0 entity.
- Build and test the OMOD against the local REST Web Services `3.5.0` (its `omod` test JAR replaces `omod-1.8`); consume ID Generation, Appointments and Initializer `2.12.0.0.25-SNAPSHOT`.
- The OMOD controller test imports `ArgumentMatchers.anyInt`; the Mockito that OpenMRS 2.8.8 brings no longer has `org.mockito.Matchers`.
- Compile and test against the platform OpenMRS core 2.8.8 instead of the legacy pinned core (HIS-0020, Director 2026-09-29; DU-02 platform pin). Consume local ID Generation, Appointments and Initializer revisions.
