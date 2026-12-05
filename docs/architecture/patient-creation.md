# OpenMRS patient creation

## Purpose and boundary

This document describes native Ozone/O3 patient registration, its OpenMRS
persistence touchpoints, and the derived propagation into Odoo, Analytics, and
SENAITE. It deliberately excludes bulk/demo patient generation.

OpenMRS is the sole authority for the clinical patient. O3 collects and submits
registration data; downstream applications receive projections after the
OpenMRS commit. A downstream failure never rolls the OpenMRS patient back.

```text
System user
   |
   v
O3 patient registration
   |-- optionally allocate an identifier
   |-- POST the core patient
   v
OpenMRS REST -> PatientService -> OpenMRS database
   |
   |-- redirect O3 to the patient chart
   |-- update OpenMRS search indexes
   |-- optionally save relationships, registration obs and photo
   |
   `-- MariaDB binlog
          |-- Odoo EIP ------> Odoo res.partner projection
          |-- Analytics -----> Kafka -> Flink -> Analytics PostgreSQL -> Superset
          `-- SENAITE EIP ---> lab-side client when the laboratory workflow needs it
```

## Ownership and entrypoints

The owning frontend package is
`@openmrs/esm-patient-registration-app` under
`frontend-o3/openmrs-esm-patient-management`. It declares:

- `patient-registration` for creation;
- `patient/{uuid}/edit` for demographic editing;
- the `add-patient-action` top-navigation extension;
- patient-photo and edit-patient extensions; and
- online and offline support for both creation and editing.

The executable route declarations are in
[`src/routes.json`](../../frontend-o3/openmrs-esm-patient-management/packages/esm-patient-registration-app/src/routes.json).

The Ozone frontend configuration files
(`ozone/ozone/distro/configs/openmrs/frontend_config/ozone-frontend-config*.json`)
configure `@openmrs/esm-patient-registration-app` with
`defaultPatientIdentifierTypes` referencing the 14-digit Egyptian National ID
identifier type (`6d2a8b4f-1e3c-4a7d-9b5e-2f8c0d4e7a61`). All other form
sections follow package defaults, exposing demographics, contact, and
relationships, with configurable fields for name, gender, birth date,
identifier, address, telephone/person attributes, photo, and death information.
The configuration schema is
[`config-schema.ts`](../../frontend-o3/openmrs-esm-patient-management/packages/esm-patient-registration-app/src/config-schema.ts).

The user must have an authenticated OpenMRS session. OpenMRS enforces `Add
Patients` for creation, `Edit Patients` for edits, and `Delete Patients` for
voiding. The current session location is attached to generated identifiers and,
when configured, to the registration encounter. A current provider is required
only when registration observations are being saved through an encounter.

Patient creation does not create a Keycloak identity, OpenMRS user, or provider.

## Identifier allocation

The reference-application-demo metadata defines the required primary patient
identifier used by this assembly. The underlying OpenMRS identifier type is
`OpenMRS ID`, which O3 presents in the clinical UI as `SEKMET Patient ID`:

| Property | Value |
|---|---|
| Identifier type (OpenMRS) | `OpenMRS ID` (presented in O3 as `SEKMET Patient ID`) |
| Identifier type UUID | `05a29f94-c0ed-11e2-94be-8c13b969e334` |
| Uniqueness | `UNIQUE` |
| Validator | Luhn Mod30 |
| Manual entry | disabled |
| Automatic generation | enabled |
| Identifier source UUID | `8549f706-7e85-4c1d-9424-217d50a2988b` |
| First base | `100000` |
| Length | seven characters |
| Character set | `0123456789ACDEFGHJKLMNPRTUVWXY` |

The canonical metadata is in:

- [`patientidentifiertypes-core_demo.csv`](../../platform/openmrs-content-referenceapplication-demo/configuration/backend_configuration/patientidentifiertypes/patientidentifiertypes-core_demo.csv);
- [`autogenerationoptions-core_demo.csv`](../../platform/openmrs-content-referenceapplication-demo/configuration/backend_configuration/autogenerationoptions/autogenerationoptions-core_demo.csv); and
- [`idgen_sequential-core_demo.csv`](../../platform/openmrs-content-referenceapplication-demo/configuration/backend_configuration/idgen/idgen_sequential-core_demo.csv).

For automatic allocation, O3 first calls:

```http
POST /openmrs/ws/rest/v1/idgen/identifiersource/{sourceUuid}/identifier
```

It then combines the returned identifier with its identifier type, current
location, and preferred flag. Identifier allocation is a separate request made
before the patient save. If the later patient save fails, the allocated value
can remain consumed; the resulting sequence gap does not create a patient.

The frontend implementation is in
[`form-manager.ts`](../../frontend-o3/openmrs-esm-patient-management/packages/esm-patient-registration-app/src/patient-registration/form-manager.ts)
and
[`patient-registration.resource.ts`](../../frontend-o3/openmrs-esm-patient-management/packages/esm-patient-registration-app/src/patient-registration/patient-registration.resource.ts).

## Core patient request

O3 builds one core patient payload with this logical shape:

```text
Patient
|-- uuid
|-- person
|   |-- uuid
|   |-- preferred name
|   |-- optional additional/local-language name
|   |-- gender
|   |-- birthdate
|   |-- birthdateEstimated
|   |-- person attributes, including telephone
|   |-- addresses
|   `-- optional death information
`-- identifiers
    `-- identifier, type, location and preferred state
```

Creation uses:

```http
POST /openmrs/ws/rest/v1/patient/
```

Editing uses:

```http
POST /openmrs/ws/rest/v1/patient/{patientUuid}
```

The REST resource requires a `person` property. It converts an embedded person
map, constructs `new Patient(person)`, and delegates to
`Context.getPatientService().savePatient(patient)`. See
[`PatientResource1_8.java`](../../platform/openmrs-module-webservices.rest/omod/src/main/java/org/openmrs/module/webservices/rest/web/v1_0/resource/openmrs1_8/PatientResource1_8.java).

`PatientServiceImpl.savePatient()` then:

1. enforces the appropriate patient privilege;
2. requires at least one active identifier;
3. validates identifier format, uniqueness, and required identifier types;
4. selects exactly one preferred identifier;
5. selects preferred name and address records; and
6. persists the patient through the OpenMRS DAO.

The service behavior is in
[`PatientServiceImpl.java`](../../platform/openmrs-core/api/src/main/java/org/openmrs/api/impl/PatientServiceImpl.java),
with object validation in
[`PatientValidator.java`](../../platform/openmrs-core/api/src/main/java/org/openmrs/validator/PatientValidator.java).

## OpenMRS persistence touchpoints

The core save persists the authoritative patient graph:

| Table | Responsibility |
|---|---|
| `person` | UUID, demographics, gender, birth/death facts, and audit columns |
| `patient` | Establishes that the same person identity is a patient |
| `person_name` | Preferred and optional additional names |
| `person_address` | Preferred address |
| `person_attribute` | Telephone and configured custom attributes |
| `patient_identifier` | Identifier, type, location, and preferred state |

`Patient` is a joined subclass of `Person`, so `patient.patient_id` and
`person.person_id` represent the same domain identity. The ORM mapping is in
[`Patient.hbm.xml`](../../platform/openmrs-core/api/src/main/resources/org/openmrs/api/db/hibernate/Patient.hbm.xml).

`PersonName`, `PatientIdentifier`, and `PersonAttribute` are Hibernate
Search-indexed. Persisting or updating these records therefore updates derived
patient-search state. Search indexes are not a second patient authority.

## Post-patient requests and transaction boundaries

After the core patient request succeeds, O3 may perform additional requests:

| Optional input | Endpoint | OpenMRS touchpoint |
|---|---|---|
| Relationships | `POST /ws/rest/v1/relationship` | `relationship` |
| Registration observations | `POST /ws/rest/v1/encounter` | `encounter`, `encounter_provider`, `obs` |
| Patient photo | multipart `POST /ws/rest/v1/obs` | complex observation and its content |

Registration observations are saved only when the form contains observation
fields and `registrationObs.encounterTypeUuid` is configured. The default is
empty, so ordinary registration does not create an encounter.

These operations are not one browser-to-backend distributed transaction. Their
order is:

1. allocate an identifier when required;
2. save the core patient;
3. save relationships;
4. save a configured registration encounter and observations; and
5. save a captured photo.

Consequently, the core patient can exist even when a later relationship,
registration observation, or photo request fails. The frontend's
`SavePatientTransactionManager.patientSaved` flag prevents recreating the
patient during an immediate form retry, but it is in-memory form state rather
than durable cross-session idempotency.

On success, O3 redirects to the configured patient-chart route. Patient search
and chart modules then read the new OpenMRS patient; they do not own another
copy.

## Offline registration

Offline support queues a FHIR-shaped Patient representation and the associated
registration data in the O3 offline synchronization service. That object is a
temporary queue representation, not a FHIR system of record.

When connectivity returns, the sync handler invokes the same online
`savePatientFormOnline()` path described above. The authoritative write still
uses OpenMRS REST. The offline implementation is in
[`offline.ts`](../../frontend-o3/openmrs-esm-patient-management/packages/esm-patient-registration-app/src/offline.ts).

## Odoo propagation

After the OpenMRS transaction commits, the Odoo EIP consumes relevant MariaDB
binlog changes through Debezium. It resolves the canonical OpenMRS FHIR
`Patient`, maps it, searches Odoo by the canonical patient UUID, and creates or
updates one `res.partner` projection.

| Odoo field | OpenMRS source |
|---|---|
| `srx_openmrs_patient_uuid` | Patient UUID and canonical cross-system identity |
| `srx_patient_identifier` | Preferred official identifier |
| `name` | All native FHIR given-name components joined with the family name |
| `phone` | First FHIR telephone contact |
| `street`, `street2`, `city`, `zip` | Home/preferred address |
| `country_id`, `state_id` | Mapped address country and state (including Arabic Egypt/governorate resolution) |
| `active` | FHIR Patient active state |

The mapping is owned by
[`PartnerMapper.java`](../../integration/eip-odoo-openmrs/odoo-openmrs/src/main/java/com/ozonehis/eip/odoo/openmrs/mapper/odoo/PartnerMapper.java)
and the canonical Odoo fields are declared by
[`Partner.java`](../../integration/eip-odoo-openmrs/odoo-openmrs/src/main/java/com/ozonehis/eip/odoo/openmrs/model/Partner.java).

Before creating a partner, the processor searches by
`srx_openmrs_patient_uuid`. A repeated create event becomes an update when the
partner already exists. The create/update/delete routing is in
[`PatientRouting.java`](../../integration/eip-odoo-openmrs/odoo-openmrs/src/main/java/com/ozonehis/eip/odoo/openmrs/routes/PatientRouting.java).

The executable Odoo property defaults patient sync to `true` unless explicitly
overridden.

Patient registration creates only the Odoo partner projection. It does not
create a sale order, invoice, payment, visit-linked finance record, or clinical
charge.

## Analytics propagation

Analytics uses an independent CDC path:

```text
OpenMRS MariaDB binlog
   -> Kafka Connect / Debezium
   -> emr.openmrs.* Kafka topics
   -> Flink streaming materialization
   -> analytics PostgreSQL patients table
   -> Superset read-only presentation
```

The OpenMRS connector captures the `openmrs` database and excludes
`openmrs.audit_log`. The current deployment wiring is in
[`docker-compose-analytics.yml`](../../deploy/compose/docker-compose-analytics.yml).

The patient materialization joins `patient`, `person`, preferred `person_name`,
preferred `person_address`, identifiers, identifier types, person attributes,
and referenced attribute concepts. It produces names, identifiers,
demographics, address, attributes, death state, creator, timestamps, UUID, and
void state. The query is
[`patients.sql`](../../analytics/ozone-analytics-queries/analytics/dsl/flattening/queries/patients.sql).

This projection is eventually consistent. OpenMRS can show the patient before
the Kafka/Flink pipeline has materialized the analytics row. Superset only
reads the projection and never writes patient data back to OpenMRS.

## SENAITE propagation

The supported workflow does not create a SENAITE client solely because an
OpenMRS patient was registered. SENAITE materializes the lab-side patient when
an active laboratory order requires it:

1. the EIP receives a FHIR bundle containing Patient, Encounter, and
   ServiceRequest;
2. it finds or creates the SENAITE Client;
3. it finds or creates the requesting Contact; and
4. it creates the Analysis Request.

The client mapper sets:

- portal type `Client`;
- title `patient name (preferred identifier)`;
- `ClientID` to the OpenMRS patient UUID; and
- parent path `/senaite/clients`.

The order-driven implementation is in
[`ServiceRequestProcessor.java`](../../integration/eip-openmrs-senaite/senaite-openmrs/src/main/java/com/ozonehis/eip/openmrs/senaite/processors/ServiceRequestProcessor.java)
and
[`ClientMapper.java`](../../integration/eip-openmrs-senaite/senaite-openmrs/src/main/java/com/ozonehis/eip/openmrs/senaite/mapper/senaite/ClientMapper.java).

### Implementation caveat

Direct SENAITE patient-create synchronization defaults to `false`, but the
patient route explicitly permits FHIR Patient update events even when that
switch is false. Its processor creates a missing SENAITE client when handling
such an allowed update. Therefore a later patient update can materialize a
client before a lab order. See
[`PatientRouting.java`](../../integration/eip-openmrs-senaite/senaite-openmrs/src/main/java/com/ozonehis/eip/openmrs/senaite/routes/PatientRouting.java).

## CDC persistence, retries and failure isolation

Odoo and SENAITE each have an independently owned EIP boundary with:

- a unique Debezium consumer/server identity;
- route-owned management event and retry state;
- persistent `/eip-home/.offsets.txt` and `/eip-home/.history.txt` files;
- downstream identity and duplicate-resistance behavior; and
- route-specific health, metrics, and logs.

The default event-reader poll interval is one second. The Odoo pair's
source-owned failed-event retry poll runs 30 seconds after startup and every
30 seconds thereafter, preserving its one ordered sequential consumer. Other
pairs retain their pair-specific defaults, commonly 30 minutes after a
two-minute initial delay. These values are declared in each pair's
`application.properties`; the Odoo values are also pinned in its Compose
assembly.

The offset and history files preserve each route's MariaDB binlog position.
Under the configured schema-only snapshot model, losing established CDC state
can cause a permanent propagation gap rather than a harmless replay. Queue
rows and offset files are transport state, not a seed, reset, or manual repair
API. Durable ownership and recovery rules are in
[`application-boundaries-and-data-flow.md`](application-boundaries-and-data-flow.md)
and
[`persistent-state-seeding-and-recovery.md`](../operations/persistent-state-seeding-and-recovery.md).

Failure isolation is therefore:

| Result | Meaning |
|---|---|
| OpenMRS succeeds; Odoo fails | Patient exists; Odoo event remains a downstream recovery concern |
| OpenMRS succeeds; Analytics lags | Patient exists; the analytics projection catches up asynchronously |
| OpenMRS succeeds; SENAITE fails | Clinical patient remains valid; laboratory propagation is recovered separately |
| Core patient succeeds; relationship/photo/registration obs fails | Patient exists with a partially completed optional registration tail |
| Identifier allocation succeeds; core patient fails | No patient exists, but the identifier sequence can contain a gap |

## Explicit non-propagations

Ordinary patient registration does not automatically create:

- a Keycloak identity, OpenMRS user, or provider;
- a visit or appointment;
- an encounter unless registration observations are configured;
- laboratory, medication, or other clinical orders;
- a diagnosis, condition, or allergy;
- an Odoo sale order, invoice, payment, or clinical charge;
- an Orthanc record; or
- OCL concepts, mappings, or metadata.

OCL provides clinical terminology that later observations, diagnoses, orders,
and forms may reference. It does not own or generate the patient record.

## Verification map

End-to-end verification should keep the authoritative and derived layers
separate:

1. verify the O3 registration request and returned patient UUID;
2. verify the OpenMRS patient, person, preferred identifier, preferred name,
   address, and attributes;
3. verify patient search and chart presentation;
4. verify any explicitly entered relationship, registration observation, and
   photo independently;
5. correlate exactly one Odoo partner by `srx_openmrs_patient_uuid`;
6. correlate the Analytics patient row by OpenMRS patient UUID;
7. verify no SENAITE client is required until the lab boundary is exercised,
   while separately testing the update-route caveat;
8. inspect route event age, retry state, offsets, and downstream business state
   when propagation does not converge; and
9. never repair a verification failure by deleting EIP queues or advancing CDC
   offsets.

Container health alone is not propagation proof. Verification requires the same
OpenMRS UUID to identify one authoritative patient and exactly one intended
downstream business projection.
