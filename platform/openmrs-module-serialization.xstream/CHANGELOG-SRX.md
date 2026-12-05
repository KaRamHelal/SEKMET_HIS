# SRX change log

## 0.3.0.0.6 — 2026-10-01

- `User.retired` stays an XML attribute: OpenMRS 2.8 `User` declares its own `retired` field instead of inheriting `BaseOpenmrsMetadata`'s. Deserialization tests compare collection members rather than collection classes.

## 0.3.0.0.5 — 2026-10-01

- Hibernate proxies from any proxy factory (ByteBuddy on OpenMRS 2.8) are recognised and unwrapped through core's `HibernateUtil.getRealObjectFromProxy`, so lazily loaded members serialize as their entity, as CGLIB proxies did on older cores. Tests follow the OpenMRS 2.8 model (no `Encounter.patientId` or `PatientIdentifierType.checkDigit`; cohort memberships).

## 0.3.0.0.4 — 2026-09-30

- `XStreamSerializer` applies core's XStream allow-list (`SimpleXStreamSerializer.setupXStreamSecurity`: the OpenMRS object hierarchy plus the `*.serializer.whitelist.types` global properties) once, on first deserialize; XStream 1.4.21 otherwise refused every OpenMRS type. The cohort test dataset carries the 2.8.8 `cohort_member` columns.

## 0.3.0.0.3 — 2026-09-30

- The test Spring context scans `org.openmrs` so the core 2.8.8 annotated entities (such as `User`) are mapped.

## 0.3.0.0.2 — 2026-09-29

- Declare the XMLUnit 1.6 test dependency that the old core test harness supplied transitively.

## 0.3.0.0.1 — 2026-09-29

- First SRX downstream revision of upstream `0.3.0`. Compile and test against the platform OpenMRS core 2.8.8 instead of the legacy pinned core (HIS-0020, Director 2026-09-29; DU-02 platform pin).
