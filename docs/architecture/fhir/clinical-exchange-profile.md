# SEKMET FHIR R4 Clinical Exchange Profile

This document describes SEKMET HIS's FHIR R4 clinical exchange boundary: what
the server exposes, how partner authentication and capability discovery work,
where emitted configuration values originate, and known conformance limitations.

## Identity

| Property | Value |
| --- | --- |
| FHIR version | `4.0.1` |
| Server software | HAPI FHIR Server 5.7.9 via `openmrs-module-fhir2` `4.2.0` |
| `CapabilityStatement.status` | `active` |
| Base URL | `https://<clinical-host>/openmrs/ws/fhir2/R4` |
| Clinical FHIR owner | OpenMRS. SENAITE, Orthanc and Odoo remain the laboratory, imaging and financial owners and are not directly exposed |
| Resources advertised | 24 |

## Authentication and capability discovery

External partner integrations authenticate using OAuth 2.0 `client_credentials`
against the SEKMET Keycloak realm at
`https://<auth-host>/realms/sekmet/protocol/openid-connect/token`.

### Capability discovery (`/metadata`)

Unauthenticated `GET /openmrs/ws/fhir2/R4/metadata` is publicly readable so
FHIR clients can inspect the `CapabilityStatement` before requesting a token.
OpenMRS Authentication (`2.3.0.0.3`) merges `authentication.whiteList` entries
declared via `OMRS_RAW_PROPERTIES` in `docker-compose-openmrs.yml` with the
entries registered by `oauth2login`, allowing `/ws/fhir2/R4/metadata` and
`/.well-known/**` to bypass the login redirect while keeping the OpenMRS Core
authentication scheme intact.

`CapabilityStatement.rest[0].security` is intentionally empty (no SMART App
Launch extension or token endpoint advertisement). Machine-to-machine partners
configure the Keycloak token endpoint out of band during onboarding; SMART App
Launch (`openmrs-module-smartonfhir`) targets clinician-launched browser apps
rather than backend service clients and is not installed.

### External partner credential (`sekmet-partner`)

One dedicated external machine identity is defined for this boundary: the
Keycloak confidential client `sekmet-partner`, using `client_credentials` only.
Its token authenticates as the OpenMRS service user
`service-account-sekmet-partner`, whose sole role, `FHIR Partner Read`, grants
native `Get …` read privileges and no write privileges. Write interactions are
therefore rejected for `sekmet-partner` even on resources where the FHIR server
exposes write endpoints.

The internal `eip` service client is reserved for internal cross-application
integration and is never issued to external callers. Provisioning, rotation,
and revocation procedures for `sekmet-partner` are documented in
[External FHIR partner access](../../operations/fhir-partner-access.md).

OpenMRS verifies token signature and expiry and resolves the user named by
`preferred_username`; it does not enforce token audience checks (standard
upstream behavior). Any valid `sekmet` realm token therefore accesses this
boundary with the privileges of its mapped OpenMRS user.

## Published read scope

The supported read-oriented clinical exchange scope covers ten resources with
`read` and `search-type` interactions. Write interactions (`create`, `update`,
`delete`, `patch`) listed below reflect underlying server capability for
privileged internal users, not the partner read profile.

| Resource | Server interactions present | Search parameters |
| --- | --- | --- |
| `Patient` | create, delete, patch, read, search-type, update | `_has`, `_id`, `_lastUpdated`, `address-city`, `address-country`, `address-postalcode`, `address-state`, `birthdate`, `death-date`, `deceased`, `family`, `gender`, `given`, `identifier`, `name` |
| `Encounter` | create, delete, patch, read, search-type, update | `_has`, `_id`, `_lastUpdated`, `_tag`, `date`, `location`, `participant`, `patient`, `subject`, `type` |
| `Observation` | create, delete, patch, read, search-type, update | `_id`, `_lastUpdated`, `category`, `code`, `date`, `encounter`, `has-member`, `patient`, `subject`, `value-concept`, `value-date`, `value-quantity`, `value-string` |
| `Condition` | create, delete, patch, read, search-type, update | `_id`, `_lastUpdated`, `category`, `clinical-status`, `code`, `onset-age`, `onset-date`, `patient`, `recorded-date`, `subject` |
| `DiagnosticReport` | create, delete, patch, read, search-type, update | `_id`, `_lastUpdated`, `based-on`, `code`, `encounter`, `issued`, `patient`, `result`, `subject` |
| `Location` | create, delete, patch, read, search-type, update | `_id`, `_lastUpdated`, `_tag`, `address-city`, `address-country`, `address-postalcode`, `address-state`, `name`, `partof` |
| `Practitioner` | create, delete, patch, read, search-type, update | `_id`, `_lastUpdated`, `address-city`, `address-country`, `address-postalcode`, `address-state`, `family`, `given`, `identifier`, `name` |
| `ServiceRequest` | **read, search-type only** | `_id`, `_lastUpdated`, `code`, `encounter`, `occurrence`, `patient`, `requester`, `subject` |
| `MedicationRequest` | **patch, read, search-type — no create** | `_id`, `_lastUpdated`, `code`, `encounter`, `fulfillerStatus`, `medication`, `patient`, `requester`, `status`, `subject` |
| `Procedure` | **read, search-type only** | `patient` |

### Unsupported resources and constraints

The following resources are not exposed:

- `Organization`
- `PractitionerRole`
- `Appointment`
- `ImagingStudy` (imaging is owned by Orthanc over DICOMweb; no FHIR projection exists)
- `DocumentReference`

Additional constraints within supported resources:

- `ServiceRequest` and `MedicationRequest` cannot be created through this boundary.
- `ServiceRequest.priority` emits `stat` for native `STAT` orders and `routine`
  otherwise (`ROUTINE` and `ON_SCHEDULED_DATE`); `urgent` and `asap` are not
  emitted.
- `Procedure` supports only the `patient` search parameter (not `_id`, `code`,
  or `_lastUpdated`).

## Complete reachable surface and machine-readable contract

In addition to the ten supported resources above, the server advertises 14
additional resources: `AllergyIntolerance`, `CarePlan`, `EpisodeOfCare`,
`Flag`, `Group`, `Immunization`, `Medication`, `MedicationDispense`,
`OperationDefinition`, `Person`, `PlanDefinition`, `RelatedPerson`, `Task`, and
`ValueSet`. Sixteen of the 24 total resources accept write interactions for
callers with write privileges (`AllergyIntolerance`, `CarePlan`, `Condition`,
`DiagnosticReport`, `Encounter`, `Group`, `Immunization`, `Location`,
`Medication`, `MedicationDispense`, `MedicationRequest` via `patch`,
`Observation`, `Patient`, `Person`, `Practitioner`, and `Task`). Resources
outside the ten-resource read scope are reachable according to OpenMRS user
privileges but are not part of the supported partner profile.

The exact advertised surface — every resource, interaction, search parameter,
include, reverse include, and operation — is published in
`contracts/fhir-clinical-exchange-capability.json`, normalized by
`tools/fhir-validator/capability-surface.jq`. The FHIR validator workflow
([`docs/operations/fhir-validator.md`](../../operations/fhir-validator.md))
normalizes the live `CapabilityStatement` with the same filter and fails on any
drift. `tools/check-fhir-capability-contract.py` validates the contract's shape
statically in CI.

## Operations

Seven operation entries (six distinct definitions) are advertised:
`$everything` on `Encounter` and `Patient`, `$lastn` and `$lastn-encounters`
on `Observation`, `$encountersWithMedicationRequests` on `Encounter`,
`$openmrsPatients` on `Patient`, and `$members` on `Group`. Each
`operation.definition` resolves (`HTTP 200 OperationDefinition`) at the public
base URL.

Each operation is advertised with a server-local canonical URL
(`<base>/OperationDefinition/<generated-id>`), including the three standard R4
operations (`Patient-everything`, `Encounter-everything`, `Observation-lastn`).
This is a HAPI FHIR 5.7.9 limitation (`ServerCapabilityStatementProvider`
constructs definitions from the server base URL), so clients identifying
standard operations by canonical URL should dereference the definition.

## Identifiers, terminology, and configuration provenance

- **Terminology:** Clinical observations carry mapped standard terminologies
  (CIEL, SNOMED CT, and LOINC where mapped in the OCL concept dictionary)
  alongside local OpenMRS concept UUIDs.
- **Patient identifiers:** Every `Patient.identifier` carries the canonical
  SEKMET FHIR URI namespace `https://sekmet-his.org/identifier/sekmet-id`
  (this URI is a canonical FHIR namespace identifier, not a dereferenceable web
  endpoint).
- **SNOMED CT URI:** Emitted canonically as `http://snomed.info/sct` (no
  trailing slash), seeded via the `fhirconceptsources` Initializer domain.

All emitted FHIR metadata values come from database-backed Initializer domains
or OpenMRS global properties rather than hardcoded Java constants:

| Emitted value | Stored in | Seeded by | Resolved by |
| --- | --- | --- | --- |
| `Coding.system` for a concept mapping | `fhir_concept_source.url` | Initializer domain `fhirconceptsources` | `ConceptTranslatorImpl.getSourceUrl()` reading `FhirConceptSource.getUrl()` |
| `Patient.identifier.system` | `fhir_patient_identifier_system.url` | Initializer domain `fhirpatientidentifiersystems` | Patient identifier translator |
| Default and maximum page size | `fhir2.paging.default`, `fhir2.paging.maximum` global properties | `initializer_config/globalproperties/fhir2-paging-props.xml` | `SearchQueryBundleProvider.preferredPageSize()` (fallback `10`) |
| Server base in `CapabilityStatement` (including `operation.definition` canonicals) | `fhir2.uriPrefix` global property | `initializer_config/globalproperties/fhir2-uri-prefix-props.xml` (`${OPENMRS_PUBLIC_URL}/openmrs/ws/fhir2`, rendered by env-substitution) | `OpenmrsFhirAddressStrategy.determineServerBase()`, evaluated before forwarded headers |

Key provenance notes:

- `FhirConstants.SNOMED_SYSTEM_URI` exists in module code, but the database row
  in `fhir_concept_source.url` takes precedence at runtime.
- Initializer domain directories match the `Domain` enum name lowercased with
  underscores removed (for example, `FHIR_PATIENT_IDENTIFIER_SYSTEMS` maps to
  `fhirpatientidentifiersystems`, using CSV columns
  `Uuid, Void/Retire, Patient identifier type, Url`).
- Setting `fhir2.uriPrefix` ensures HAPI FHIR's cached `CapabilityStatement`
  always emits the public base URL even when internal EIP containers query
  `http://openmrs:8080` first during startup.

## Errors, paging, and edge limits

- **Errors:** Missing or unsupported resources (`GET /Organization`,
  `GET /Patient/<unknown>`) return HTTP `404` with `application/fhir+json`
  `OperationOutcome` bodies; unsupported search parameters (`Procedure?code=`)
  return HTTP `400` `OperationOutcome`. Nginx does not intercept upstream API
  errors under `/openmrs/`.
- **Paging:** `fhir2.paging.default` and `fhir2.paging.maximum` are set to
  `1000`, and paginated Bundles include standard `next` links.
- **Reverse includes:** `openmrs-module-fhir2` (`4.2.0.0.2-SNAPSHOT`) includes
  `DeclaredRevIncludesInterceptor` so `CapabilityStatement` advertises
  `searchRevInclude` only on the seven resources that actually declare reverse
  includes (`Encounter`, `Location`, `Medication`, `MedicationRequest`,
  `Observation`, `Patient`, `Practitioner`), preventing HAPI FHIR 5.7.9 from
  synthesizing unimplemented `_revinclude` entries.
- **Edge rate limits:** The clinical API location (`/openmrs/`, covering REST
  and FHIR) enforces per-client rate limiting (100 req/s sustained, `burst=300
  nodelay`, 150 concurrent connections, returning HTTP `429` above threshold)
  with a 180s `proxy_read_timeout`. O3 browser pages enforce 40 req/s,
  `burst=80`, and 60 concurrent connections.

## Known conformance gaps and frontend typings

Strict HL7 FHIR R4 validation against base profiles currently surfaces three
known conformance classes:

1. **Unpublished extension definitions:** OpenMRS emits standard OpenMRS
   extension URIs (`http://fhir.openmrs.org/ext/person-attribute`,
   `…/ext/address`, `…/ext/patient/identifier#location`,
   `…/ext/non-coded-condition`,
   `http://fhir.openmrs.org/R4/StructureDefinition/diagnosis-rank`), and
   `openmrs-module-orderexpansion` emits the SEKMET canonical namespace URI
   `https://sekmet-his.org/fhir/StructureDefinition/service-fulfillment` on
   `MedicationRequest`. No resolvable `StructureDefinition` package is currently
   published for strict offline validators.
2. **R4 vital-signs profile alignment:** Vital-sign Observations currently omit
   the `vital-signs` category, store systolic and diastolic blood pressure as
   separate Observations rather than a single `85354-9` panel, omit LOINC codes
   on respiratory rate (`9279-1`) and oxygen saturation (`2708-6`), and use
   `mmHg` instead of UCUM `mm[Hg]`.
3. **Interpretation display text:** `fhir2` populates `Coding.display` from the
   OpenMRS enum name (for example, `Critically Low`) rather than the HL7 display
   (`Critical low`), which the O3 vitals app currently maps back by display
   string (`mapFhirInterpretationToObservationInterpretation`).

**Frontend TypeScript typings:** The O3 frontend pins `@types/fhir` `0.0.31`
(STU3) to match upstream `openmrs-esm-core`, while the server serves R4. Most
used fields are identical across STU3 and R4, and the three divergent clinical
shapes carry explicit local R4 interfaces (`FhirR4Observation`,
`FhirR4DiagnosticReport` in `esm-patient-orders-app`, and
`FHIRObservationResource` in `esm-patient-tests-app`). TypeScript types are
erased at build time and do not affect runtime payloads.

## Scope disclaimer

This profile documents the clinical FHIR R4 surface exposed by OpenMRS inside
SEKMET HIS. It is not a formal external interoperability certification claim;
organizations integrating external systems should run the HL7 FHIR validator
suite against their target deployment and verify conformance against their
local regulatory requirements.
