# "Common Reports" OpenMRS module
Common Reports bundles reports defined and evaluated by the [OpenMRS Reporting module](https://github.com/openmrs/openmrs-module-reporting).

It bundles two groups of reports:
1. **All-use reports** that are activated by default or
1. **Use-case specific reports** that need to be explicitely activated through Initializer's ['jsonkeyvalues'](https://github.com/mekomsolutions/openmrs-module-initializer/blob/master/readme/jsonkeyvalues.md#domain-jsonkeyvalues).<br/>:warning: Common Reports holds a hard dependency on Initializer ⇒ both modules need to be installed for Common Reports to work properly.

The SRX source build compiles the inherited EMR API compatibility tests against
the test-only 1.19 artifacts. Runtime EMR API ownership remains with the
separately assembled source-built module.

## List of Embedded Reports:
### General use reports (always activated)
* Patient History - an easy-to-read report of the entire patient file, or sections of the patient file, rendered as a PDF and that is printer friendly.
* Data Extracts reports - those are flattened tables provided as CSV extracts and available for various domains of OpenMRS data model
  * Appointments
  * Concepts
  * Conditions
  * Diagnoses
  * Encounters
  * Observations
  * Orders
  * Patients
  * Programs
  * Visits

### Opt-in Reports
#### Cambodia
* [MoH HC1](https://docs.google.com/spreadsheets/d/1AD59mP88wzTeV9pe3YyrBri4X7AFNnnqik4l1pTSaUs/edit?usp=sharing) '_I. Outpatient Consultation (OPD)_' report
* [MPA Guidelines]([https://drive.google.com/file/d/0B5RYtMgBysYHOTk1cFpBNVpDdEE/view?usp=sharing](https://drive.google.com/file/d/0B5RYtMgBysYHOTk1cFpBNVpDdEE/view?resourcekey=0-aywPbI3lhr8bVV2Kvw5XFA)) for Health Center Development 2008 ~ 2015 '_Outpatient Record Book_'
#### Haiti
* [MSPP: New Episodes of Diseases](readme/newEpisodesOfDiseases.md) report
* [MSPP: Lab](readme/MSPPlab.md) report
* [MSPP: Visits](readme/MSPPvisits.md) report
* [MSPP: Emergency](readme/MSPPemergency.md) report
* [MSPP: Family Planning](readme/MSPPfamilyPlanning.md) report
* [MSPP: Chronic Illnesses](readme/MSPPchronicIllnesses.md) report
* [MSPP: Antenatal](readme/MSPPantenatal.md) report
* [MSPP: Vaccination](readme/MSPPvaccination.md) report
* [MSPP: Child Care](readme/MSPPchildCareDiseases.md) report
* [Disbursement](readme/Disbursement.md) report

## SRX downstream revision 1.6.0.0.6-SNAPSHOT

Drop the `reporting-api-2.0` and `reporting-api-2.4` dependencies: the local Reporting 2.1.0 has no such split artifacts, and `reporting-api` covers them.

Earlier SRX changes that remain in effect:

- Build and test against the local Reporting `2.1.0` and Calculation `2.0.0`, which production runs; Reporting 1.21/1.24 could not be proxied on Spring 5.
- Tests: the MySQL-backed helpers no longer clash with the core 2.8.8 test base `setupDatabaseConnection`, and `Module` uses the 7-argument constructor.
- The patient history report embeds image obs as a PNG data URI from the core 2.8.8 complex-obs raw view; the removed `AbstractHandler.getComplexDataFile` made it fail with `NoSuchMethodError` on image obs.
- Compile and test against the platform OpenMRS core 2.8.8 instead of the legacy pinned core (HIS-0020, Director 2026-09-29; DU-02 platform pin).
- Disable the inherited `maven-java-formatter-plugin` (no skip property) so builds never rewrite committed sources (HIS-0020, Director 2026-09-29).
