# SRX downstream changelog — referencedemodata

## 2.6.1.0.49 — 2026-10-05

- Consume Initializer `2.12.0.0.47-SNAPSHOT`; no behavior changes.

## 2.6.1.0.48 — 2026-10-05

- Consume Initializer `2.12.0.0.46-SNAPSHOT`; no behavior changes.

## 2.6.1.0.47 — 2026-10-02

- OMOD tests run on the Servlet 4 API, declared first so that openmrs-web's transitive servlet-api 2.x no longer supplies javax.servlet (Spring 5.3's mock response calls Servlet 3+ methods); the test Hibernate configuration maps every Appointments 2.1.0 entity.

## 2.6.1.0.46 — 2026-10-02

- Consume Initializer `2.12.0.0.45-SNAPSHOT`; no behavior changes.

## 2.6.1.0.45 — 2026-10-02

- Consume Initializer `2.12.0.0.44-SNAPSHOT` and ID Generation `5.0.4.0.9`; no behavior changes.

## 2.6.1.0.44 — 2026-10-02

- Consume Initializer `2.12.0.0.43-SNAPSHOT` and ID Generation `5.0.4.0.8`; no behavior changes.

## 2.6.1.0.43 — 2026-10-01

- Consume Initializer `2.12.0.0.42-SNAPSHOT`; no behavior changes.

## 2.6.1.0.42 — 2026-10-01

- Consume Appointments `2.1.0.0.13` and Initializer `2.12.0.0.41-SNAPSHOT`; no behavior changes.

## 2.6.1.0.41 — 2026-10-01

- Consume Initializer `2.12.0.0.40-SNAPSHOT`; no behavior changes.

## 2.6.1.0.40 — 2026-10-01

- Consume Initializer `2.12.0.0.39-SNAPSHOT`; no behavior changes.

## 2.6.1.0.39 — 2026-10-01

- Consume Initializer `2.12.0.0.38-SNAPSHOT`; no behavior changes.

## 2.6.1.0.38 — 2026-10-01

- Consume Initializer `2.12.0.0.37-SNAPSHOT`; no behavior changes.

## 2.6.1.0.37 — 2026-10-01

- Consume Initializer `2.12.0.0.36-SNAPSHOT`; no behavior changes.

## 2.6.1.0.36 — 2026-10-01

- Consume Initializer `2.12.0.0.35-SNAPSHOT`; no behavior changes.

## 2.6.1.0.35 — 2026-10-01

- Consume Initializer `2.12.0.0.34-SNAPSHOT`; no behavior changes.

## 2.6.1.0.34 — 2026-10-01

- Consume Appointments `2.1.0.0.12` and Initializer `2.12.0.0.33-SNAPSHOT`; no behavior changes.

## 2.6.1.0.33 — 2026-10-01

- Consume Initializer `2.12.0.0.32-SNAPSHOT`; no behavior changes.

## 2.6.1.0.32 — 2026-10-01

- Consume Initializer `2.12.0.0.31-SNAPSHOT`; no behavior changes.

## 2.6.1.0.31 — 2026-10-01

- Consume Initializer `2.12.0.0.30-SNAPSHOT`; no behavior changes.

## 2.6.1.0.30 — 2026-10-01

- Consume Appointments `2.1.0.0.11` and Initializer `2.12.0.0.29-SNAPSHOT`; no behavior changes.

## 2.6.1.0.29 — 2026-09-30

- Consume ID Generation and Initializer `2.12.0.0.28-SNAPSHOT`; no behavior changes.

## 2.6.1.0.28 — 2026-09-30

- Consume Initializer `2.12.0.0.27-SNAPSHOT`; no behavior changes.

## 2.6.1.0.27 — 2026-09-30

- Consume Appointments `2.1.0.0.10` and Initializer `2.12.0.0.26-SNAPSHOT`; no behavior changes.

## 2.6.1.0.26 — 2026-09-30

- Build and test the OMOD against the local REST Web Services `3.5.0` (its `omod` test JAR replaces `omod-1.8`); consume ID Generation, Appointments and Initializer `2.12.0.0.25-SNAPSHOT`.

## 2.6.1.0.25 — 2026-09-30

- The OMOD controller test imports `ArgumentMatchers.anyInt`; the Mockito that OpenMRS 2.8.8 brings no longer has `org.mockito.Matchers`.

## 2.6.1.0.24 — 2026-09-30

- Consume Initializer `2.12.0.0.24-SNAPSHOT`; no behavior changes.

## 2.6.1.0.23 — 2026-09-30

- Consume Initializer `2.12.0.0.23-SNAPSHOT`; no behavior changes.

## 2.6.1.0.22 — 2026-09-30

- Consume Initializer `2.12.0.0.22-SNAPSHOT`; no behavior changes.

## 2.6.1.0.21 — 2026-09-30

- Consume ID Generation `5.0.4.0.5`, Appointments `2.1.0.0.8` and Initializer `2.12.0.0.21-SNAPSHOT`; no behavior changes.

## 2.6.1.0.20 — 2026-09-30

- Consume ID Generation `5.0.4.0.4`, Appointments `2.1.0.0.7` and Initializer `2.12.0.0.20-SNAPSHOT`; no behavior changes.

## 2.6.1.0.19 — 2026-09-29

- Consume ID Generation `5.0.4.0.3`, Appointments `2.1.0.0.6` and Initializer `2.12.0.0.19-SNAPSHOT`; no behavior changes.

## 2.6.1.0.18 — 2026-09-29

- Compile and test against the platform OpenMRS core 2.8.8 instead of the legacy pinned core (HIS-0020, Director 2026-09-29; DU-02 platform pin). Consume local ID Generation, Appointments and Initializer revisions.

## 2.6.1.0.17 — 2026-09-29

- Consume Initializer `2.12.0.0.17-SNAPSHOT`; no behavior changes.

## 2.6.1.0.16 — 2026-09-29

- Consume Initializer `2.12.0.0.16-SNAPSHOT`; no behavior changes.

## 2.6.1.0.15 — 2026-09-29

- Consume Appointments `2.1.0.0.4` and Initializer `2.12.0.0.15-SNAPSHOT`; no
  behavior changes.

## 2.6.1.0.14 — 2026-09-29

- Consume Initializer `2.12.0.0.14-SNAPSHOT` (HIS-0027 D7); no behavior
  changes.

## 2.6.1.0.13 — 2026-09-27

- Consume Appointments `2.1.0.0.3` and Initializer `2.12.0.0.13-SNAPSHOT`
  (HIS-0020 D228); no behavior changes.

## 2.6.1.0.12 — 2026-09-26

- Consume FHIR2 `4.2.0.0.3-SNAPSHOT` and Initializer `2.12.0.0.12-SNAPSHOT`
  (HIS-0028 D11); no behavior changes.

## 2.6.1.0.11 — 2026-09-26

- Consume the source-built Appointments and Initializer revisions.

- `2.6.1.0.10` compiles against Initializer `2.12.0.0.10-SNAPSHOT`; no behavior
  changes.
- `2.6.1.0.9` compiles against Bed Management `7.2.0.0.3`; no behavior changes.

- `2.6.1.0.8` compiles against Initializer `2.12.0.0.9-SNAPSHOT` and Bed
  Management `7.2.0.0.2`; no behavior changes.
- `2.6.1.0.7` compiles against Initializer `2.12.0.0.8-SNAPSHOT`; no behavior
  changes.
- `2.6.1.0.6` compiles against Initializer `2.12.0.0.7-SNAPSHOT`; no behavior
  changes.
- `2.6.1.0.5` compiles against Initializer `2.12.0.0.6-SNAPSHOT`; no behavior
  changes.
- `2.6.1.0.4` makes the explicit Egyptian V2 cohort the native generator's
  sole supported patient dataset: full Arabic names, linked guardians,
  age-appropriate ward and bed paths, Egyptian addresses, profile vitals,
  allergies and correlated TestOrders. The scheduled task consumes its own
  count; OpenMRS no longer manufactures lab results or terminal SENAITE Tasks.
- `2.6.1.0.3` compiles against the local ID Generation producer `5.0.4.0.1`
  and Initializer `2.12.0.0.5-SNAPSHOT`; no behavior changes.
- `2.6.1.0.2` compiles against fhir2 4.2 only: the retired fhir2 1.7.0
  `api-2.1`/`api-2.2` compatibility dependencies are removed and the activator
  test uses fhir2 4.2's `searchForTasks(TaskSearchParams)` (HIS-0020 D201).
- `2.6.1.0.1` preserves upstream `2.6.1` and corrects where demo activity is
  placed. Registration resolves through `SekmetHospitalLocations` to locations
  tagged `Login Location` that are not wards, and admission to locations tagged
  `Admission Location`, replacing a random root location and a hardcoded
  `Inpatient Ward` lookup. Resolution is by tag rather than by name so it
  survives a rename and a fresh database, and it fails loudly when the
  hospital's locations are absent rather than placing patients arbitrarily.
  Dependency coordinates for fhir2, initializer and appointments were aligned
  to the assembled local producer versions in the same change, as the module
  standard requires of a local producer.
