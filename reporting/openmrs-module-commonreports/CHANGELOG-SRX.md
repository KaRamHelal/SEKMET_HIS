# SRX change log

## 1.6.0.0.6-SNAPSHOT — 2026-09-30

- Drop the `reporting-api-2.0` and `reporting-api-2.4` dependencies: the local Reporting 2.1.0 has no such split artifacts, and `reporting-api` covers them.

## 1.6.0.0.5-SNAPSHOT — 2026-09-30

- Build and test against the local Reporting `2.1.0` and Calculation `2.0.0`, which production runs; Reporting 1.21/1.24 could not be proxied on Spring 5.

## 1.6.0.0.4-SNAPSHOT — 2026-09-30

- Tests: the MySQL-backed helpers no longer clash with the core 2.8.8 test base `setupDatabaseConnection`, and `Module` uses the 7-argument constructor.

## 1.6.0.0.3-SNAPSHOT — 2026-09-29

- The patient history report embeds image obs as a PNG data URI from the core 2.8.8 complex-obs raw view; the removed `AbstractHandler.getComplexDataFile` made it fail with `NoSuchMethodError` on image obs.

## 1.6.0.0.2-SNAPSHOT — 2026-09-29

- Compile and test against the platform OpenMRS core 2.8.8 instead of the legacy pinned core (HIS-0020, Director 2026-09-29; DU-02 platform pin).

## 1.6.0.0.1-SNAPSHOT — 2026-09-29

- First SRX downstream revision of upstream `1.6.0-SNAPSHOT`. Disable the inherited `maven-java-formatter-plugin` (no skip property) so builds never rewrite committed sources (HIS-0020, Director 2026-09-29); no behavior changes.
