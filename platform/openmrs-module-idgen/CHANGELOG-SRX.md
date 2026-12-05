# SRX change log

## 5.0.4.0.9 — 2026-10-02

- Tests that generate identifiers run without a test transaction, so generation's own REQUIRES_NEW transaction sees and updates committed data (the read-uncommitted connections of 5.0.4.0.8 made it block on the test's row locks and changed the pool concurrency guard's semantics).

## 5.0.4.0.8 — 2026-10-02

- Test connections read uncommitted (`hibernate.connection.isolation=1`), so identifier generation's REQUIRES_NEW transaction sees the test dataset; each test class runs in its own JVM because that transaction commits its log entries. The obsolete `;mvcc=true` URL override is gone.

## 5.0.4.0.7 — 2026-09-30

- The anonymous `patientServiceTarget` child bean that configures identifier validators is `autowire-candidate="false"`, so core's service stays the single `PatientService` for by-type injection (HTML Form Entry 7 tag handlers failed on two candidates). The test log entries belong to users the 2.8.8 standard dataset has.

## 5.0.4.0.6 — 2026-09-30

- The API test session factory scans `org.openmrs` for the core 2.8.8 annotated entities; the OMOD tests use the core servlet API (4.0.1) and the local REST Web Services `3.5.0` test JARs.

## 5.0.4.0.5 — 2026-09-30

- The OMOD depends on the local Legacy UI OMOD (`provided`) for the legacy admin extension that moved out of OpenMRS core.

## 5.0.4.0.4 — 2026-09-30

- The concurrency test uses `@Transactional(propagation = NOT_SUPPORTED)` in place of the Spring 3 `@NotTransactional`.

## 5.0.4.0.3 — 2026-09-29

- `@Authorized` uses `PrivilegeConstants.EDIT_PATIENT_IDENTIFIERS`, which replaces the removed `OpenmrsConstants.PRIV_EDIT_PATIENT_IDENTIFIERS` with the same privilege name.

## 5.0.4.0.2 — 2026-09-29

- Compile and test against the platform OpenMRS core 2.8.8 instead of the legacy pinned core (HIS-0020, Director 2026-09-29; DU-02 platform pin).

## 2026-09-23 — `5.0.4.0.1`

- Preserve upstream `5.0.4` and add one MariaDB-only changeset that stores
  `idgen_auto_generation_option.uuid` as `char(38)`, like every other OpenMRS
  uuid column. Upstream changeset `6b164990` declares `columnDataType="UUID"`,
  which MariaDB 10.7+ creates as its native `uuid` type on a fresh database.
  The Debezium MySQL connector cannot parse that type, so the analytics
  snapshot of a cold OpenMRS database failed (HIS-0020 cold build). The
  upstream changeset is not rewritten; the new one runs only where the native
  type exists and is marked ran everywhere else.

## 2026-09-14

- Backport current upstream's Mockito inline static-context test ownership for
  both remaining PowerMock test classes so the unchanged ID generation module
  is qualified on the supported Java 17 toolchain.

## 2026-09-01

- Defer the existing identifier-pool scheduler until module activation, start
  it only after the daemon task is enabled, and disable it when the module
  stops.
- Verify that lifecycle directly on the supported VPS JDK with native module
  objects instead of the legacy PowerMock/Mockito reflection stack, which
  cannot initialize on Java 17.
