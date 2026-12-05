# SRX change log

## 1.14.0.0.5 — 2026-10-02

- Tests use Reporting 2.1.0's `reporting-api-tests` test-jar, which now owns `ReportingMatchers`.

## 1.14.0.0.4 — 2026-10-01

- Compile and test against the module versions SRX builds from source: Reporting 2.1.0, ReportingREST 2.0.0.0.1, REST 3.5.0, Serialization XStream 0.3.0.0.6 and Calculation 2.0.0.

## 1.14.0.0.3 — 2026-09-30

- Build and test against App Framework `2.18.0`; `2.0` uses the Spring 3 `ref local` XML that core 2.8.8 rejects.

## 1.14.0.0.2 — 2026-09-29

- `StringArrayToCohortConverter` adds members with `Cohort.addMember`; on 2.x `getMemberIds()` returns a copy, so cohort parameters were silently empty. Servlet API follows core (4.0.1).

## 1.14.0.0.1 — 2026-09-29

- First SRX downstream revision of upstream `1.14.0`. Compile and test against the platform OpenMRS core 2.8.8 instead of the legacy pinned core (HIS-0020, Director 2026-09-29; DU-02 platform pin).
