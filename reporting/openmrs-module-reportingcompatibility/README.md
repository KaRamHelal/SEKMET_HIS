[![Build Status](https://travis-ci.org/openmrs/openmrs-module-reportingcompatibility.svg?branch=master)](https://travis-ci.org/openmrs/openmrs-module-reportingcompatibility)

openmrs-module-reportingcompatibility
=====================================

OpenMRS Reporting Compatibility Module

The master branch of this module exists to support implementations running OpenMRS platform 2.x and above.

For those running in a 1.x platform environment, please use the following branches instead:
* Less than 1.11 : Use the 1.5.x branch
* 1.11+ : Use the 1.x branch

## SRX downstream revision 2.11.0.0.4

Declares `reportingcompatibility.serializer.whitelist.types` (its report and cohort definition packages), so saved legacy report schemas deserialize under OpenMRS 2.7+'s XStream allow-list instead of failing with ForbiddenClassException; test datasets carry the NOT NULL `obs.status`.

Earlier SRX changes that remain in effect:

- The test Spring context scans `org.openmrs` for the core 2.8.8 annotated entities; the OMOD declares the core servlet API (4.0.1).
- Declare the XMLUnit 1.6 test dependency that the old core test harness supplied transitively.
- Compile and test against the platform OpenMRS core 2.8.8 instead of the legacy pinned core (HIS-0020, Director 2026-09-29; DU-02 platform pin).
