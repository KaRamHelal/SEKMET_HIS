# SRX downstream changelog

## 3.7.3.0.9 — 2026-10-01

- A cohort membership saved without a start date starts now, as core's `CohortMembership` does (`cohort_member.start_date` is NOT NULL); clients that omitted it got a constraint error.

## 3.7.3.0.8 — 2026-10-01

- The OMOD puts the Servlet 4 API first on the classpath, which Legacy UI 2.1.0 needs; the API service tests give members the start date the OpenMRS 2.x schema requires.

## 3.7.3.0.7 — 2026-10-01

- Compile against the Legacy UI that production runs (`2.1.0`) instead of removing it: `AdminList` extends its `AdministrationSectionExt`. Legacy UI 1.2 (Spring 4) broke the OMOD test context on OpenMRS 2.8; the OMOD tests open `java.sql` to PowerMock.

## 3.7.3.0.6 — 2026-10-01

- The unused Legacy UI 1.2 dependency is removed (its Spring 4 web context broke the OMOD test context on OpenMRS 2.8); the OMOD tests open `java.sql` to PowerMock.

## 3.7.3.0.5 — 2026-09-30

- The OMOD tests take `MainResourceControllerTest` from the REST Web Services `3.5.0` OMOD test JAR, where 3.x keeps it.

## 3.7.3.0.4 — 2026-09-30

- The API test Hibernate configuration is core 2.8.8 `hibernate.cfg.xml` without `CohortMembership`, plus the module mappings (HIS-0020 D231); the OMOD builds and tests against the local REST Web Services `3.5.0`, and its tests open `java.time` for PowerMock.

## 3.7.3.0.3 — 2026-09-29

- PowerMock no longer redefines JDK XML packages in the OMOD tests (`java.xml` module access).

## 3.7.3.0.2 — 2026-09-29

- Compile and test against the platform OpenMRS core 2.8.8 instead of the legacy pinned core (HIS-0020, Director 2026-09-29; DU-02 platform pin).

## 3.7.3.0.1 — 2026-09-26

- Correct the native Cohort edit privilege name to match the registered OpenMRS privilege.
