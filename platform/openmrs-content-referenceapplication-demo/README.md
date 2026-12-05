# <u>Content Package of the demo data in the Reference Application</u>

This content package contains all the demo metadata for the reference application. 
🎁 Think of this like a **“starter kit”**, as it contains the metadata set-up that most teams would need (e.g. common Labs, Diagnoses, Drugs, etc). 

We still recommend that teams review configuration for accuracy and appropriateness before launching an EMR in production. 

⚠️ NOTE: The baseline metadata _required_ to run a version of O3 is found in the [Reference Application Content Package](https://github.com/openmrs/openmrs-content-referenceapplication).

## SRX Egyptian residence hierarchy

The native Address Hierarchy content now contains Egypt, 27 governorates and
365 districts. Its Arabic names were derived from
[`open-admin-data/egypt-administrative-divisions`](https://github.com/open-admin-data/egypt-administrative-divisions)
at commit `76b47b22872288c0d8b0c757975980e6986945e8` (CC-BY-4.0), with nine
spacing corrections to district labels. The governorate and district structure
was checked against the Egyptian CAPMAS administrative-units guide. The
patient's street/building remains free text. This package is loaded through
OpenMRS Address Hierarchy's existing content importer, not by database inserts.

The prior Cambodian entries are replaced only on an exact release whose
preflight proves that no patient address or address-hierarchy association is
retained. An older release carrying the Cambodian input cannot reactivate over
the Egyptian state.
