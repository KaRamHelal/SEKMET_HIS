OpenMRS Module Appointments Backend
=================================
This repository acts as the back end for the **Bahmni Appointment Scheduling**.

## SRX downstream behavior

Version `2.1.0.0.1` preserves upstream 2.1.0 and adds one native service
location invariant: when an Appointment Service Definition has a configured
Location, a new appointment must use that same Location. Services without a
configured Location retain upstream behavior. Provider rotas and weekly hours
remain administrator-owned native state.

## Packaging
```mvn clean package```

The output is the OMOD file:
```openmrs-module-appointments/omod/target/appointments-[VERSION].omod```
## License

[MPL 2.0 w/ HD](http://openmrs.org/license/) © [OpenMRS Inc](http://www.openmrs.org/).

For further details, refer [OpenMRS License FAQ](https://wiki.openmrs.org/display/RES/OpenMRS+License+FAQ).

## SRX downstream revision 2.1.0.0.13

Appointment search by example unproxies its associations (a lazily loaded location matched nothing); a waitlist appointment without times is no longer reported as service-unavailable, and an end at or before its start is a validation error; voiding is not refused by the service-location rule (HIS-0020 D236).

Earlier SRX changes that remain in effect:

- The `appointment.properties` placeholder configurer ignores placeholders it cannot resolve, as FHIR2's does: it no longer resolves other modules' `${...}` text across the whole Spring context (HTML Form Entry's Velocity `${DOLLAR}` failed every context that loaded both). Integration tests follow the current location and conflict rules.
- Tests open `java.nio.file` to PowerMock; the controller tests stub the three-argument `validateAndSave` the controllers call; the test roles get OpenMRS 2.8's `Get Global Properties` through the Authenticated role, as core grants it.
- The tests open `java.text` as well for PowerMock; the API test dataset no longer turns the admin person into a patient (2.8.8 loads it as a `Person` first).
- The tests open `java.time` and `java.util.stream` for PowerMock.
- The atom-feed tests declare PowerMock; consume Teleconsultation `2.0.0.0.2`.
- Declare the PowerMock test dependencies that the old core test harness supplied transitively; PowerMock no longer redefines JDK XML packages.
- `com.sun.mail:javax.mail` is `provided` at compile time: core 2.8.8 no longer exposes the mail API transitively and ships it at runtime.
- Compile and test against the platform OpenMRS core 2.8.8 instead of the legacy pinned core (HIS-0020, Director 2026-09-29; DU-02 platform pin). Consume local Teleconsultation `2.0.0.0.1`.
- Tests run on surefire 3.5.4 (JDK 17). Earlier: Missing scheduling metadata never refuses a booking (HIS-0020 D228): a provider without a weekly schedule works within the service hours and a physician with no specialty assigned may be booked. Weekly availability responses carry `voided`.
