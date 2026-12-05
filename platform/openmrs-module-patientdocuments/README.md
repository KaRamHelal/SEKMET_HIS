# "Patient Documents" OpenMRS module

SRX builds downstream revision `1.1.0.0.3` from upstream `1.1.0`. Its existing
encounter PDF report uses the queued request's user, the encounter's clinical
provider, the form's native translations and the bundled Arabic font. It
prints the primary identifier UUID as a localized `Patient ID` label while
retaining its native `OpenMRS ID` metadata name and stored value. The
public PatientDocuments print endpoints and report definition stay unchanged;
see [encounter printing](readme/EncounterPrinting.md) and
[SRX change log](CHANGELOG-SRX.md). The existing Initializer API dependency
uses the repository's assembled producer version.

Patient Documents provides comprehensive document generation and printing capabilities for OpenMRS. It bundles reports defined and evaluated by the [OpenMRS Reporting module](https://github.com/openmrs/openmrs-module-reporting) and extends functionality to support a wide range of document generation needs:

- Patient clinical reports and summaries
- Fast-print functionality for patient management applications (e.g., Queues and clerical views)
- Administrative documents and receipts for billing
- API-based report generation for integration with other modules and external systems
- Standardized printing services across the OpenMRS platform


It bundles two groups of reports:
1. **All-use reports** that are activated by default or
1. **Use-case specific reports** that need to be explicitely activated through Initializer's ['jsonkeyvalues'](https://github.com/mekomsolutions/openmrs-module-initializer/blob/master/readme/jsonkeyvalues.md#domain-jsonkeyvalues).<br/>:warning: Patient Documents holds a hard dependency on Initializer ⇒ both modules need to be installed for Patient Documents to work properly.

## List of Embedded Reports:
### General use reports (always activated)
* [Patient Identifier Sticker](readme/PatientIdSticker.md) - an easy-to-read report for generating printable patient ID stickers, rendered as a PDF using the [Patient ID Sticker XSLT Template](readme/PatientIdStickerXSL.md)

## SRX downstream revision 1.1.0.0.42

Consume Initializer `2.12.0.0.47-SNAPSHOT`; no behavior changes.

Earlier SRX changes that remain in effect:

- Drop the `serialization.xstream-api-1.9` and `-1.10` dependencies, which the local Serialization XStream 0.3.0 line does not produce; `api` covers them.
- Consume Initializer `2.12.0.0.22-SNAPSHOT`. Drop the `serialization.xstream-api-2.0` dependency, which the local Serialization XStream 0.3.0 line does not produce.
