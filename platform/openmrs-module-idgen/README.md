[![Build Status](https://travis-ci.org/openmrs/openmrs-module-idgen.svg?branch=master)](https://travis-ci.org/openmrs/openmrs-module-idgen)

openmrs-module-idgen
====================

Provides patient identifier generation for other OpenMRS modules

## SRX runtime note

The assembled runtime version is `5.0.4.0.1`: upstream `5.0.4` with one
downstream MariaDB changeset that keeps `idgen_auto_generation_option.uuid` as
`char(38)` so Debezium can snapshot a fresh database (see `CHANGELOG-SRX.md`).

The scheduled pool refill executor remains the module's native scheduler. It is
started by `IdgenModuleActivator` only after OpenMRS has supplied the daemon
token and enabled the task, avoiding a premature unauthenticated first run.

## SRX downstream revision 5.0.4.0.9

Tests that generate identifiers run without a test transaction, so generation's own REQUIRES_NEW transaction sees and updates committed data (the read-uncommitted connections of 5.0.4.0.8 made it block on the test's row locks and changed the pool concurrency guard's semantics).

Earlier SRX changes that remain in effect:

- Test connections read uncommitted (`hibernate.connection.isolation=1`), so identifier generation's REQUIRES_NEW transaction sees the test dataset; each test class runs in its own JVM because that transaction commits its log entries. The obsolete `;mvcc=true` URL override is gone.
- The anonymous `patientServiceTarget` child bean that configures identifier validators is `autowire-candidate="false"`, so core's service stays the single `PatientService` for by-type injection (HTML Form Entry 7 tag handlers failed on two candidates). The test log entries belong to users the 2.8.8 standard dataset has.
- The API test session factory scans `org.openmrs` for the core 2.8.8 annotated entities; the OMOD tests use the core servlet API (4.0.1) and the local REST Web Services `3.5.0` test JARs.
- The OMOD depends on the local Legacy UI OMOD (`provided`) for the legacy admin extension that moved out of OpenMRS core.
- The concurrency test uses `@Transactional(propagation = NOT_SUPPORTED)` in place of the Spring 3 `@NotTransactional`.
- `@Authorized` uses `PrivilegeConstants.EDIT_PATIENT_IDENTIFIERS`, which replaces the removed `OpenmrsConstants.PRIV_EDIT_PATIENT_IDENTIFIERS` with the same privilege name.
- Compile and test against the platform OpenMRS core 2.8.8 instead of the legacy pinned core (HIS-0020, Director 2026-09-29; DU-02 platform pin).
