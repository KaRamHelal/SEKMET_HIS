# SRX downstream changes

## 2.2.0.0.8 — 2026-10-01

- Consume Serialization XStream `0.3.0.0.6`; no behavior changes.

## 2.2.0.0.7 — 2026-10-01

- Consume Serialization XStream `0.3.0.0.5`; no behavior changes.

## 2.2.0.0.6 — 2026-09-30

- Depend on the local HTML Widgets OMOD (`provided`) as well: HTML Widgets 2.x keeps its web handler classes, which the template editor uses, in the OMOD.

## 2.2.0.0.5 — 2026-09-30

- Build and test against the local Reporting `2.1.0`, Calculation `2.0.0`, HTML Widgets `2.0.1` (`htmlwidgets-api`) and Serialization XStream, which production runs; Reporting 0.9.7 could not be proxied on Spring 5.

## 2.2.0.0.4 — 2026-09-30

- The API test session factory scans `org.openmrs` for the core 2.8.8 annotated entities.

## 2.2.0.0.3 — 2026-09-30

- The legacy summary controller uses OpenMRS 2.x APIs: non-voided drug orders from `getAllOrdersByPatient`, `Obs.getValueAsString(Locale)` and the first active encounter provider in place of the removed `Encounter.getProvider()`.

## 2.2.0.0.2 — 2026-09-29

- Depend on the local Legacy UI OMOD (`provided`) for the legacy web extensions and portlet controller that moved out of core; drop an unused Spring 3 import.

## 2.2.0.0.1 — 2026-09-29

- Compile and test against the platform OpenMRS core 2.8.8 instead of the legacy pinned core (HIS-0020, Director 2026-09-29; DU-02 platform pin).

## 2026-09-14 — Java 17 test qualification

- Remove the unsupported `MaxPermSize` test JVM option while retaining the
  upstream Surefire version, locale, heap and production packaging.
