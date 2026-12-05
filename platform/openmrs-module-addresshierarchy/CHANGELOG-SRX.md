# SRX change log

## 2.21.0.0.8 — 2026-10-01

- Each test class runs in its own JVM (`reuseForks=false`): OpenMRS 2.8's JUnit 4 test base does not reload its standard data after a `@DirtiesContext` class gets a fresh in-memory database. The service test's Neighborhood level uses `ADDRESS_3` (OpenMRS 2.8's `PersonAddress` has no `neighborhoodCell`), and the i18n tests read message-file locales without Liquibase 3.

## 2.21.0.0.7 — 2026-09-30

- Tests run headless (`-Djava.awt.headless=true`).

## 2.21.0.0.6 — 2026-09-30

- The API tests unpack only the exti18n test helpers (not its tests), declare `exti18n.TestsMessageSource`, and give the fake exti18n module a file, as core 2.8.8 message basenames require; the OMOD tests use the core servlet API (4.0.1).

## 2.21.0.0.5 — 2026-09-30

- The OMOD test session factory scans `org.openmrs`; the API tests unpack the exti18n 1.0.0 test classes without its stale `TestingApplicationContext.xml`, whose session factory does not scan the core 2.8.8 annotated entities.

## 2.21.0.0.4 — 2026-09-30

- `AdvancedFeaturesController` saves the updater task with `SchedulerService.saveTaskDefinition` (the 2.x name; the reflective fallback is gone); the test Spring context scans `org.openmrs` for the core 2.8.8 annotated entities.

## 2.21.0.0.3 — 2026-09-30

- The OMOD depends on the local Legacy UI OMOD (`provided`) for the legacy admin extension and layout portlet classes that moved out of OpenMRS core.

## 2.21.0.0.2 — 2026-09-29

- Tests follow the OpenMRS 2.8.8 API: the application data directory is set through `OpenmrsUtil.setApplicationDataDirectory` and `Module` uses the 7-argument constructor.

## 2.21.0.0.1 — 2026-09-29

- First SRX downstream revision of upstream `2.21.0`. Compile and test against the platform OpenMRS core 2.8.8 instead of the legacy pinned core (HIS-0020, Director 2026-09-29; DU-02 platform pin).
