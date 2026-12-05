# SRX change log

## 2.11.0.0.4 — 2026-10-01

- Declares `reportingcompatibility.serializer.whitelist.types` (its report and cohort definition packages), so saved legacy report schemas deserialize under OpenMRS 2.7+'s XStream allow-list instead of failing with ForbiddenClassException; test datasets carry the NOT NULL `obs.status`.

## 2.11.0.0.3 — 2026-09-30

- The test Spring context scans `org.openmrs` for the core 2.8.8 annotated entities; the OMOD declares the core servlet API (4.0.1).

## 2.11.0.0.2 — 2026-09-29

- Declare the XMLUnit 1.6 test dependency that the old core test harness supplied transitively.

## 2.11.0.0.1 — 2026-09-29

- First SRX downstream revision of upstream `2.11.0`. Compile and test against the platform OpenMRS core 2.8.8 instead of the legacy pinned core (HIS-0020, Director 2026-09-29; DU-02 platform pin).
