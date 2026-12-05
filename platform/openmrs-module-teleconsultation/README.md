# openmrs-module-teleconsultation
OpenMRS Module for Teleconsultation Appointments

This module is used to generate teleconsultation link. Its intended to do all interfacing and communications relevant for teleconsultation

## Packaging
```mvn clean package```

The output is the OMOD file:
```openmrs-module-teleconsultation/omod/target/teleconsultation-[VERSION].omod```
## License

[MPL 2.0 w/ HD](http://openmrs.org/license/) © [OpenMRS Inc](http://www.openmrs.org/).

For further details, refer [OpenMRS License FAQ](https://wiki.openmrs.org/display/RES/OpenMRS+License+FAQ).

## SRX downstream revision 2.0.0.0.2

Servlet API follows core (4.0.1); PowerMock no longer redefines JDK XML packages in the API tests.

Earlier SRX changes that remain in effect:

- Compile and test against the platform OpenMRS core 2.8.8 instead of the legacy pinned core (HIS-0020, Director 2026-09-29; DU-02 platform pin).
