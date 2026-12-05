# SRX changelog

## 1.6.0.0.8-SNAPSHOT — 2026-10-01

- Missing or retired provider speciality attribute types no longer refuse a sign-in (HIS-0020 D228): the account signs in and only the speciality projection is skipped, with a warning.

## 1.6.0.0.7-SNAPSHOT — 2026-10-01

- The OMOD tests exclude the OpenMRS module parent's PowerMock 1.5, whose Mockito 1 mock maker overrode the module's inline mock maker; the tests do not use PowerMock.

## 1.6.0.0.6-SNAPSHOT — 2026-09-29

- Disable the inherited `maven-java-formatter-plugin` (no skip property) so builds never rewrite committed sources (HIS-0020, Director 2026-09-29); no behavior changes.

## 1.6.0.0.5-SNAPSHOT — 2026-09-26

- Project primary and additional native Appointments specialties to Provider attributes at sign-in.

## 1.6.0.0.4-SNAPSHOT

- OpenMRS's first start on an empty database runs after the servlet context is
  initialised, which then refuses registrations. `CustomDispatcherServlet`
  defers only that refusal (logging `OAUTH2LOGIN_REGISTRATION=DEFERRED`) instead
  of failing the whole context; the release lifecycle restarts OpenMRS once and
  requires the endpoint (HIS-0020 D209). Any other registration failure stays
  fatal.

## 1.6.0.0.3-SNAPSHOT

- Consume Authentication `2.3.0.0.3`. No oauth2login source behavior changes.

## 1.6.0.0.2-SNAPSHOT

- Consume Authentication `2.3.0.0.2`. No oauth2login source behavior changes.

## 1.6.0.0.1-SNAPSHOT

- Consume Authentication `2.3.0.0.1` (late `authentication.whiteList` read).
  No oauth2login source behavior changes; the revision records the changed
  `authenticationModuleVersion` production input.
