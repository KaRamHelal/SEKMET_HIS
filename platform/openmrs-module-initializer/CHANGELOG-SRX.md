# SRX change log

## 2.12.0.0.47-SNAPSHOT — 2026-10-05

- The `beds` domain keeps occupancy and one mapping per bed: a new bed starts `AVAILABLE` and an existing bed's status is never changed; a bed's ward, room and layout cell are written only when they differ, and a moved bed leaves its old cell empty; a voided bed is removed through `deleteBed`, which refuses an occupied bed.

## 2.12.0.0.46-SNAPSHOT — 2026-10-05

- Add the `bedtypes` and `beds` domains (HIS-0020 D238 amendment 2): api-2.7 loaders, active only with Bed Management, persist through `BedManagementService`. Test-first revision: a load sets every declared bed `AVAILABLE` and saves its ward, room and layout cell again, as Bed Management's REST update does; `BedsLoaderIntegrationTest` states the occupancy-preserving, one-mapping behavior the next revision delivers. No hospital configuration uses the domains yet.

## 2.12.0.0.45-SNAPSHOT — 2026-10-02

- Test-only: api-2.7's test Hibernate configuration maps Appointments' service attribute and attribute type, which the service definition references; the Liquibase checksum test deletes the concepts it commits; the loaders-order test omits domains whose loaders live in api-2.5 or in modules SRX tests without; the ExtI18n address hierarchy messages test is excluded, as SRX deploys no ExtI18n.

## 2.12.0.0.44-SNAPSHOT — 2026-10-02

- Tests run without Data Filter, which needs Hibernate Search 5 classes that core 2.8 removed and broke every api-2.3/2.5 context; api-2.7 tests have Event 4.0.0, which Billing 2.3.0's order listener implements. Tests of loaders that cannot activate on core 2.8.8 and whose modules SRX does not deploy are excluded: core 2.1.1-2.5.4 Liquibase, Metadata Sharing, Data Filter and Bahmni Core.

## 2.12.0.0.43-SNAPSHOT — 2026-10-02

- Tests run without Provider Management 2.13, which predates core 2.8's own ProviderRole and whose converter bean collides with emrapi 3.4's; its retired loader's integration test is excluded. SRX deploys no providermanagement.

## 2.12.0.0.42-SNAPSHOT — 2026-10-01

- Compile and test against the module versions SRX builds from source: Queue 3.0.0, Reporting 2.1.0 (no split `reporting-api-2.0`), Calculation 2.0.0, emrapi 3.4.0, Stock Management 3.0.0 and Billing 2.3.0. The old Stock Management 2.0.2 used `LuceneQuery`, which OpenMRS 2.8 removed.

## 2.12.0.0.41-SNAPSHOT — 2026-10-01

- Consume Appointments `2.1.0.0.13`; no behavior changes.

## 2.12.0.0.40-SNAPSHOT — 2026-10-01

- Consume Cohort `3.7.3.0.9`; no behavior changes.

## 2.12.0.0.39-SNAPSHOT — 2026-10-01

- Tests add an EL implementation (App Framework's validator factory needs one; the web container supplies it at runtime) and use core 2.8.8's commons-lang3 3.18.0 (Liquibase 4.32 needs it); the location attribute test matches the null class its static-mocked `Context.loadClass` returns.

## 2.12.0.0.38-SNAPSHOT — 2026-10-01

- api-2.7 drops the old split FHIR2 2.2.0 artifacts (`fhir2-api-2.5`, `fhir2-api-2.6`), whose classes FHIR2 4.2 already contains; base API tests follow OpenMRS 2.8.8 (`allow_decimal`, Mockito 3 null matching, Guava daemon-token cache, blank-to-null saves, Liquibase 4 resource accessor).

## 2.12.0.0.37-SNAPSHOT — 2026-10-01

- Tests keep the in-memory database open between connections (the slow 2.8 test contexts outlived the legacy base's 30 s close delay and lost the schema); the base API tests register both base attribute-type beans; api-2.8 also keeps the module parent's PowerMock 1.5 off its test classpath; api-bahmni tests drop emrapi-api-1.12, whose beans collide with emrapi-api's on OpenMRS 2.8.

## 2.12.0.0.36-SNAPSHOT — 2026-10-01

- Consume Patient Flags `3.0.10.0.9`; no behavior changes.

## 2.12.0.0.35-SNAPSHOT — 2026-10-01

- Consume Patient Flags `3.0.10.0.8`; no behavior changes.

## 2.12.0.0.34-SNAPSHOT — 2026-10-01

- Every module tests on OpenMRS 2.8.8 again (HIS-0020 D234, superseding D232): HTML Form Entry 7.0.0, App Framework 2.18.0, and the 2.8 forms of `LiquibaseLoader`, the test bases and the test Hibernate configuration. A test-only registrar gives the base API's tests the base `AttributeTypesProxyService` when no version-specific one is defined.

## 2.12.0.0.33-SNAPSHOT — 2026-10-01

- Tests use Mockito 3.12.4 (PowerMock 2.0.9's line) instead of the module parent's Mockito 1.9.5, and leave the parent's PowerMock 1.5 mock maker off the test classpath; consume Appointments `2.1.0.0.12`.

## 2.12.0.0.32-SNAPSHOT — 2026-10-01

- Consume Cohort `3.7.3.0.8`, Patient Flags `3.0.10.0.7` and Serialization XStream `0.3.0.0.6`; the OCL test keeps upstream's `deleteAllData() throws Exception` on the 2.1.1 base (D232).

## 2.12.0.0.31-SNAPSHOT — 2026-10-01

- Consume Cohort `3.7.3.0.7`; no behavior changes.

## 2.12.0.0.30-SNAPSHOT — 2026-10-01

- `api` … `api-2.7` again test against upstream's per-module OpenMRS platforms (2.1.1 … 2.7.8) with upstream's HTML Form Entry 4.0.0 and App Framework 2.14.0; `api-2.8` stays on 2.8.8 (HIS-0020 D232). The base test bases, `LiquibaseLoader` and the Provider Management test mapping return to upstream's form for those cores.

## 2.12.0.0.29-SNAPSHOT — 2026-10-01

- Consume the revised Serialization XStream, Address Hierarchy, Appointments and Cohort; no behavior changes.

## 2.12.0.0.28-SNAPSHOT — 2026-09-30

- Consume the revised ID Generation and Address Hierarchy; no behavior changes.

## 2.12.0.0.27-SNAPSHOT — 2026-09-30

- `InitializerLogConfigurator2_4Test` moves from `api-2.4/src/main` to `src/test`; it compiled only while the old core put JUnit on the main classpath.

## 2.12.0.0.26-SNAPSHOT — 2026-09-30

- Consume the revised Address Hierarchy, Appointments and Serialization XStream; no behavior changes.

## 2.12.0.0.25-SNAPSHOT — 2026-09-30

- The tests use HTML Form Entry `7.0.0` and App Framework `2.18.0`, whose Spring configuration loads on OpenMRS 2.8.8; consume the revised ID Generation, Address Hierarchy and Appointments.

## 2.12.0.0.24-SNAPSHOT — 2026-09-30

- The OCL loader integration test overrides `deleteAllData()` without `throws Exception`, matching the OpenMRS 2.8.8 test base.

## 2.12.0.0.23-SNAPSHOT — 2026-09-30

- `LiquibaseLoader` and the validator pass a typed `(ChangeSetExecutorCallback) null` to `DatabaseUpdater.executeChangelog`, as `LiquibaseLoader2_5` already does; OpenMRS 2.8.8 added a `Map` overload that made the untyped call ambiguous.

## 2.12.0.0.22-SNAPSHOT — 2026-09-30

- Consume Cohort `3.7.3.0.5`. Drop the `serialization.xstream-api-2.0` dependency: the local Serialization XStream 0.3.0 line has no `api-2.0` artifact, and its `api` covers 2.x.

## 2.12.0.0.21-SNAPSHOT — 2026-09-30

- PowerMock 2.0.9 (`powermock-api-mockito2`) replaces 1.6.1, which cannot run with the core 2.8.8 Mockito; consume the revised Address Hierarchy, Appointments, Cohort, ID Generation and Serialization XStream.

## 2.12.0.0.20-SNAPSHOT — 2026-09-30

- Consume the revised Address Hierarchy, Appointments and ID Generation; tests use the OpenMRS 2.8.8 7-argument `Module` constructor.

## 2.12.0.0.19-SNAPSHOT — 2026-09-29

- Consume the revised Address Hierarchy, Appointments, Cohort, ID Generation and Serialization XStream; the validator compiles against OpenMRS core 2.8.8 and Spring 5.3.30.

## 2.12.0.0.18-SNAPSHOT — 2026-09-29

- Compile and test against the platform OpenMRS core 2.8.8 instead of the legacy pinned core (HIS-0020, Director 2026-09-29; DU-02 platform pin). Consume local Appointments, Cohort, ID Generation, Address Hierarchy and Serialization XStream revisions.

## 2.12.0.0.17-SNAPSHOT — 2026-09-29

- Set the value reference of `Attribute|` appointment service attributes before save: the Appointments service, unlike core services, does not serialize attribute values, so release git-11b6a7a8880f failed with a null `valueReference` (HIS-0027 D7).

## 2.12.0.0.16-SNAPSHOT — 2026-09-29

- Disable the inherited `maven-java-formatter-plugin` (no skip property) so builds never rewrite committed sources (HIS-0020, Director 2026-09-29); no behavior changes.

## 2.12.0.0.15-SNAPSHOT — 2026-09-29

- Consume Appointments `2.1.0.0.4`; no Initializer behavior changes.

## 2.12.0.0.14-SNAPSHOT — 2026-09-29

- Load appointment service attribute types (`attributetypes` Entity name
  `AppointmentService`) and appointment service `Attribute|` columns when the
  Appointments module is running (HIS-0027 D7).

## 2.12.0.0.13-SNAPSHOT — 2026-09-27

- Consume Appointments `2.1.0.0.3` (HIS-0020 D228); no Initializer behavior
  changes.

## 2.12.0.0.12-SNAPSHOT — 2026-09-26

- Consume FHIR2 `4.2.0.0.3-SNAPSHOT` and Patient Flags `3.0.10.0.6`
  (HIS-0028 D11); no Initializer behavior changes.

## 2.12.0.0.11-SNAPSHOT — 2026-09-26

- Consume the source-built Appointments API revision used by native specialty metadata.

## Current downstream revision

- `2.12.0.0.10-SNAPSHOT` compiles against Patient Flags `3.0.10.0.5`; no
  Initializer behavior changes.
- `2.12.0.0.9-SNAPSHOT` compiles against the local producers Patient Flags
  `3.0.10.0.4`, Metadata Mapping `2.0.0.0.1` and Open Concept Lab `3.1.0.0.1`
  instead of the published Metadata Mapping `1.3.4`/`1.6.0` and Open Concept Lab
  `2.4.0`; no Initializer behavior changes.
- `2.12.0.0.8-SNAPSHOT` compiles against Patient Flags `3.0.10.0.3`; no
  Initializer behavior changes.
- `2.12.0.0.7-SNAPSHOT` compiles against Patient Flags `3.0.10.0.2`; no
  Initializer behavior changes.
- `2.12.0.0.6-SNAPSHOT` compiles against the local Patient Flags producer
  `3.0.10.0.1` instead of the published `3.0.9`; no Initializer behavior
  changes.
- `2.12.0.0.5-SNAPSHOT` compiles against the local ID Generation producer
  `5.0.4.0.1` instead of the published `4.6.0`; no Initializer behavior
  changes.
- `2.12.0.0.4-SNAPSHOT` consumes FHIR2 `4.2.0.0.2-SNAPSHOT`; no Initializer
  behavior changes.
- `2.12.0.0.3-SNAPSHOT` removes obsolete `fhir2-api-2.5` test dependencies from
  `api-2.4` and `api-2.5` discontinued in upstream FHIR2.
- `2.12.0.0.2-SNAPSHOT` removes obsolete `fhir2-api-2.1` and `fhir2-api-2.2`
  dependencies discontinued in upstream FHIR2.
- `2.12.0.0.1-SNAPSHOT` preserves upstream `2.12.0` and extends `DrugLineProcessor`
  to support native OpenMRS `Drug` fields: `combination`, `maximum daily dose`,
  `minimum daily dose`, and `dose limit units`.
