openmrs-module-patientsummary
=============================

Provides the ability for users to define their own, customized patient summaries.

SEKMET retains the upstream module and its Surefire ownership. The downstream
Java 17 qualification removes only the obsolete PermGen option; module code,
coordinates and packaging are unchanged.

For full documentation, please visit: https://wiki.openmrs.org/display/docs/Patient+Summary+Module

## SRX downstream revision 2.2.0.0.8

Consume Serialization XStream `0.3.0.0.6`; no behavior changes.

Earlier SRX changes that remain in effect:

- Depend on the local HTML Widgets OMOD (`provided`) as well: HTML Widgets 2.x keeps its web handler classes, which the template editor uses, in the OMOD.
- Build and test against the local Reporting `2.1.0`, Calculation `2.0.0`, HTML Widgets `2.0.1` (`htmlwidgets-api`) and Serialization XStream, which production runs; Reporting 0.9.7 could not be proxied on Spring 5.
- The API test session factory scans `org.openmrs` for the core 2.8.8 annotated entities.
- The legacy summary controller uses OpenMRS 2.x APIs: non-voided drug orders from `getAllOrdersByPatient`, `Obs.getValueAsString(Locale)` and the first active encounter provider in place of the removed `Encounter.getProvider()`.
- Depend on the local Legacy UI OMOD (`provided`) for the legacy web extensions and portlet controller that moved out of core; drop an unused Spring 3 import.
- Compile and test against the platform OpenMRS core 2.8.8 instead of the legacy pinned core (HIS-0020, Director 2026-09-29; DU-02 platform pin).
