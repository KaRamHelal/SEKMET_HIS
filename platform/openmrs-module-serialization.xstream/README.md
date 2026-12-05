serialization.xstream
=====================

XStream implementation of OpenMRS serialization

## SRX downstream revision 0.3.0.0.6

`User.retired` stays an XML attribute: OpenMRS 2.8 `User` declares its own `retired` field instead of inheriting `BaseOpenmrsMetadata`'s. Deserialization tests compare collection members rather than collection classes.

Earlier SRX changes that remain in effect:

- Hibernate proxies from any proxy factory (ByteBuddy on OpenMRS 2.8) are recognised and unwrapped through core's `HibernateUtil.getRealObjectFromProxy`, so lazily loaded members serialize as their entity, as CGLIB proxies did on older cores. Tests follow the OpenMRS 2.8 model (no `Encounter.patientId` or `PatientIdentifierType.checkDigit`; cohort memberships).
- `XStreamSerializer` applies core's XStream allow-list (`SimpleXStreamSerializer.setupXStreamSecurity`: the OpenMRS object hierarchy plus the `*.serializer.whitelist.types` global properties) once, on first deserialize; XStream 1.4.21 otherwise refused every OpenMRS type. The cohort test dataset carries the 2.8.8 `cohort_member` columns.
- The test Spring context scans `org.openmrs` so the core 2.8.8 annotated entities (such as `User`) are mapped.
- Declare the XMLUnit 1.6 test dependency that the old core test harness supplied transitively.
- Compile and test against the platform OpenMRS core 2.8.8 instead of the legacy pinned core (HIS-0020, Director 2026-09-29; DU-02 platform pin).
