# SRX change log

## 2.1.0.0.13 — 2026-10-01

- Appointment search by example unproxies its associations (a lazily loaded location matched nothing); a waitlist appointment without times is no longer reported as service-unavailable, and an end at or before its start is a validation error; voiding is not refused by the service-location rule (HIS-0020 D236).

## 2.1.0.0.12 — 2026-10-01

- The `appointment.properties` placeholder configurer ignores placeholders it cannot resolve, as FHIR2's does: it no longer resolves other modules' `${...}` text across the whole Spring context (HTML Form Entry's Velocity `${DOLLAR}` failed every context that loaded both). Integration tests follow the current location and conflict rules.

## 2.1.0.0.11 — 2026-10-01

- Tests open `java.nio.file` to PowerMock; the controller tests stub the three-argument `validateAndSave` the controllers call; the test roles get OpenMRS 2.8's `Get Global Properties` through the Authenticated role, as core grants it.

## 2.1.0.0.10 — 2026-09-30

- The tests open `java.text` as well for PowerMock; the API test dataset no longer turns the admin person into a patient (2.8.8 loads it as a `Person` first).

## 2.1.0.0.9 — 2026-09-30

- The tests open `java.time` and `java.util.stream` for PowerMock.

## 2.1.0.0.8 — 2026-09-30

- The atom-feed tests declare PowerMock; consume Teleconsultation `2.0.0.0.2`.

## 2.1.0.0.7 — 2026-09-30

- Declare the PowerMock test dependencies that the old core test harness supplied transitively; PowerMock no longer redefines JDK XML packages.

## 2.1.0.0.6 — 2026-09-29

- `com.sun.mail:javax.mail` is `provided` at compile time: core 2.8.8 no longer exposes the mail API transitively and ships it at runtime.

## 2.1.0.0.5 — 2026-09-29

- Compile and test against the platform OpenMRS core 2.8.8 instead of the legacy pinned core (HIS-0020, Director 2026-09-29; DU-02 platform pin). Consume local Teleconsultation `2.0.0.0.1`.

## 2.1.0.0.4 — 2026-09-29

- Test runner surefire 2.10 → 3.5.4: the 2011 runner's isolated class loader let
  an old `xml-apis` shadow JDK 17 `java.xml`, so the service mapper tests failed
  in setup. No runtime behaviour changes.

## 2.1.0.0.3 — 2026-09-27

- Missing scheduling metadata never refuses a booking (HIS-0020 D228): a provider
  without a weekly schedule of their own works within the service hours, and a
  physician with no specialty assigned may be booked. A configured schedule or
  a real specialty mismatch still refuses it.
- Weekly availability responses carry `voided`, the same field the save
  contract accepts, so editors can keep voided rows voided.

## 2.1.0.0.2 — 2026-09-26

- Validate physician appointment specialty against native Provider attributes on all save paths.

## Current downstream revision

- `2.1.0.0.1` preserves upstream `2.1.0` and carries the adopted native
  service-unavailability, provider substitution, Cairo-time and conflict
  behavior assembled by SEKMET.
