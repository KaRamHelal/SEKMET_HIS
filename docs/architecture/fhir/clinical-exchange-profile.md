# SEKMET FHIR R4 Clinical Exchange — measured boundary profile

**Status: draft, not published, not claimable.** This document satisfies the
authoring half of `FHIR-P01`. It does not make the profile true: `FHIR-P02`
through `FHIR-P10` remain `NOT_RUN`, and `PROD-C01` remains `UNSELECTED`. No
external client exists and none is authorized.

Every statement below is measured against the accepted Golden v4 release, not
intended or designed. Where the measured boundary is wrong or incomplete, this
document records that rather than describing what it should have been. The
owning plan is HIS-0022; the measurement is HIS-0022-D-22.

## Identity

| Property | Measured value |
| --- | --- |
| FHIR version | `4.0.1` |
| Server software | HAPI FHIR Server 5.7.9 via `openmrs-module-fhir2` 4.2.0 |
| `CapabilityStatement.status` | `active` |
| Base URL | `https://sekmet-clinical.example.org/openmrs/ws/fhir2/R4` |
| Clinical FHIR owner | OpenMRS. SENAITE, Orthanc and Odoo remain the laboratory, imaging and financial owners and are not directly exposed |
| Resources advertised | 24 |

## Authentication

OAuth 2.0 `client_credentials` against the SEKMET Keycloak realm at
`https://sekmet-auth.example.org/realms/sekmet/protocol/openid-connect/token`.

**The server does not advertise this.** `CapabilityStatement.rest[0].security`
is empty: no `service` coding, no SMART extension, no token endpoint. A client
cannot discover how to authenticate from the server itself.

**`/metadata` requires a credential.** Unauthenticated it returns HTTP 401.
FHIR clients conventionally read `CapabilityStatement` *before* obtaining a
token, so capability discovery is impossible for a caller that does not already
hold one.

`/metadata` and `/.well-known/**` are whitelisted in the Authentication
facade's `authentication.whiteList` as of 2026-09-21. That whitelist was inert
on every release through 2026-09-22, including the one assembling
Authentication `2.3.0.0.1`: the facade reads its configuration from Context
runtime properties, which carry no `authentication.*` keys here.
Authentication `2.3.0.0.2` reads the whitelist from the runtime-properties
file. **That did not make discovery public.** Measured on 2026-09-23 against
release `git-c3c1bfa28089-20260923T010337Z-1536289`: the running `openmrs`
container loads `authentication-2.3.0.0.2.omod`, whose `AuthenticationConfig`
contains the runtime-file fallback, and `openmrs-runtime.properties` carries
the whitelist line. Yet anonymous `GET /metadata` still returns `401` with
`Location: /openmrs/oauth2login`, meaning the facade's `AuthenticationFilter`
rejects the request before the `fhir2` filter, which exempts `/metadata`, is
reached. The Java process resolves that same file as its runtime-properties
file. The core `ModuleFilter` runs on `REQUEST` only, so `fhir2`'s internal
forward to `/ms/fhir2Servlet` is not re-filtered. The cause is open.
Authenticated callers are unaffected: a partner token reads `/metadata` like
any other resource.

The cause was found the same day. The oauth2login activator writes
`/oauth2login,/oauth2logout` into the configured whitelist at startup, and
`2.3.0.0.2` reads the file only when that list is empty, so it never read the
file. Authentication `2.3.0.0.3` adds the file's entries to the configured
ones. Its unit test failed against `2.3.0.0.2` on exactly this state and passes
after the fix. Anonymous discovery becomes public at the first release that
assembles `2.3.0.0.3`, pending live verification. The empty `security` element
remains, deliberately: automatic discovery is required by no `FHIR-P` gate, a
partner learns the token endpoint from this document during setup, and
`HIS-0022-D-26` records why the SMART App Launch module is the wrong answer to
it — that module serves clinician-launched browser apps, not machine-to-machine
partners. Ownership between the
`fhir2` module and the edge is not yet established, and neither is being
changed until it is.

### The external partner credential

One external machine identity exists for this boundary: the Keycloak client
`sekmet-partner` (HIS-0031 D2 to D4). It is confidential and uses
`client_credentials` only. Its token authenticates as the OpenMRS user
`service-account-sekmet-partner`, whose only role, `FHIR Partner Read`, holds
native `Get …` privileges and no write privilege. It can therefore read and
search the advertised resources, and every write interaction is refused for it
even where the server advertises one. The internal `eip` client is never issued
externally (`HIS-0022-D-12`). Issuing, rotating and revoking it are described in
[external FHIR partner access](../../operations/fhir-partner-access.md).

OpenMRS verifies only a token's signature and expiry, then resolves the user
named by `preferred_username`; it does not check the token's audience. Any
valid `sekmet` realm token therefore reaches this boundary with the privileges
of the OpenMRS user it names. That is inherited upstream behavior and unchanged
by the partner client.

## Published read scope

Ten of the fifteen resources in the strategy's candidate scope are present. The
`create`, `update`, `delete` and `patch` interactions listed below are **server
capability, not published scope**: this profile is read-oriented and publishes
`read` and `search-type` only.

| Resource | Interactions present | Search parameters |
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

## Unsupported — publish these as explicitly absent

Five candidate resources are **not exposed at all**:

- `Organization`
- `PractitionerRole`
- `Appointment`
- `ImagingStudy`
- `DocumentReference`

`ImagingStudy` and `DocumentReference` are absent by architecture: Orthanc owns
imaging over DICOMweb and no FHIR projection exists. `Organization`,
`PractitionerRole` and `Appointment` have no recorded reason.

Further absences within present resources:

- `ServiceRequest` cannot be created. A referral or order write is not
  available through this boundary.
- `ServiceRequest.priority` is `stat` for a native STAT order and `routine`
  otherwise (ROUTINE and ON_SCHEDULED_DATE); `urgent` and `asap` are never
  emitted (HIS-0028 D11).
- `MedicationRequest` cannot be created.
- `Procedure` supports **only** the `patient` search parameter — it cannot be
  searched by `_id`, `code` or `_lastUpdated`.

## Complete reachable surface — published

The supported v1 scope above is read and search on ten resources. It is not
everything a credential can reach, and this profile does not pretend otherwise.
The server advertises **24 resources**; **16 of them accept writes** (`create`,
`update`, `delete` or `patch`) to any credential that can reach the base URL:

`AllergyIntolerance`, `CarePlan`, `Condition`, `DiagnosticReport`, `Encounter`,
`Group`, `Immunization`, `Location`, `Medication`, `MedicationDispense`,
`MedicationRequest` (`patch` only), `Observation`, `Patient`, `Person`,
`Practitioner`, `Task`.

Reachable but outside the supported scope: `AllergyIntolerance`, `CarePlan`,
`EpisodeOfCare`, `Flag`, `Group`, `Immunization`, `Medication`,
`MedicationDispense`, `OperationDefinition`, `Person`, `PlanDefinition`,
`RelatedPerson`, `Task`, `ValueSet`. They are published so that no client is
misled about what the boundary exposes; they are not supported scope, and no
behaviour of theirs is promised. Restricting what a partner credential can
reach is `FHIR-P07` and has not been done.

### Machine-readable surface

The exact advertised surface — every resource, interaction, search parameter,
include, reverse include and operation — is published as
`contracts/fhir-clinical-exchange-capability.json`, normalized by
`tools/fhir-validator/capability-surface.jq`. The FHIR validator diagnostic
(`docs/operations/fhir-validator.md`) normalizes the live `CapabilityStatement`
with the same filter and fails the run on any difference (`FHIR-P02`). A change
to the server surface therefore requires a deliberate update of this
publication. `tools/check-fhir-capability-contract.py` guards the contract's
shape statically.

## Operations

Seven operation entries (six distinct definitions) are advertised:
`$everything` on `Encounter` and `Patient`, `$lastn` and `$lastn-encounters`
on `Observation`, `$encountersWithMedicationRequests` on `Encounter`,
`$openmrsPatients` on `Patient` and `$members` on `Group`. Every
`operation.definition` resolves (HTTP 200 `OperationDefinition`) at the public
base.

Each is advertised with a **server-local** canonical,
`<base>/OperationDefinition/<generated-id>`. For the three standard R4
operations — `Patient-everything`, `Encounter-everything`,
`Observation-lastn` — the HL7 canonical is not referenced, so a client that
recognizes standard operations by canonical URL must dereference ours. This is
a HAPI FHIR 5.7.9 limitation: `ServerCapabilityStatementProvider` builds every
definition as base + `OperationDefinition/` + a generated name, and
`@Operation` has no canonical attribute. The other four are OpenMRS-specific
and correctly server-local. The official HL7 validator reports all seven as
`information` ("definition could not be found") because it resolves only
loaded packages.

## Identifiers and terminology

**Terminology is present and mapped.** Measured across 25 sampled
`Observation` resources: CIEL on 25/25, SNOMED CT on 21/25, LOINC on 15/25,
plus the local concept UUID on every one. The concept dictionary emits real
terminology; this was previously assumed to be the largest delivery risk and
is not.

**Identifiers are qualified.** Every `Patient.identifier` carries
`system: https://sekmet-his.org/identifier/sekmet-id` (the canonical SEKMET
namespace), seeded through the
`fhirpatientidentifiersystems` Initializer domain. Re-measured 2026-09-23 on
release `git-9544e58cc805-20260922T191827Z-4097171`: 50 of 50 sampled
identifiers qualified.

**The SNOMED system URI is canonical** — `http://snomed.info/sct`, no trailing
slash (21 of 25 sampled `Observation` resources carry SNOMED CT). It is a
database row seeded by the `fhirconceptsources` domain, not the module
constant.

Where every one of these values is stored, seeded and resolved is mapped in
[configuration provenance](configuration-provenance.md). None of them lives in
application code.

**The SNOMED system URI was non-canonical** — emitted as
`http://snomed.info/sct/` with a trailing slash, which strict validators
reject. Corrected in the same distro domain, and likewise pending activation.

## Frontend typings

The O3 frontend types FHIR payloads against the ambient `fhir` namespace from
`@types/fhir` 0.0.31, which is **STU3**, while this boundary serves R4. The pin
matches upstream `openmrs-esm-core`, which has no migration planned.

Measured: 233 usages of 15 symbols across 147 files, of which about 95% are on
types R4 did not change. Twelve sites use genuinely divergent types, and three
already carry deliberate local corrections — `FhirR4Observation` and
`FhirR4DiagnosticReport` in `esm-patient-orders-app`, and a hand-rolled
`FHIRObservationResource` in `esm-patient-tests-app`.

`HIS-0022-D-25` records the decision not to migrate and the exact evidence.
This affects no published behaviour: TypeScript types are erased, so the
emitted JavaScript is identical either way. It is a developer-facing
correctness risk only, bounded to those twelve sites.

## Errors

Unsupported and missing resources return FHIR `OperationOutcome` bodies with
`application/fhir+json`: `GET /Organization` and `GET /Patient/<unknown>` both
return 404 `OperationOutcome`; an unsupported search parameter
(`Procedure?code=`) returns 400 with `OperationOutcome` diagnostics.
Re-measured 2026-09-23. The earlier branded-HTML response was the edge
intercepting upstream errors; the Clinical `location /openmrs/` no longer
intercepts them.

## Paging and limits

- `fhir2.paging.default` and `fhir2.paging.maximum` are both set to `1000` by
  the distro, against the module's own fallback of `10`. Inherited from the
  upstream import, never an SRX decision.
- A bare `GET /Medication` returns 1000 of 26,749 entries as a 1.18 MB Bundle.
  Realistic patient-scoped queries return far fewer records and never reach the
  cap.
- Bundles carry a working `next` link.
- The edge rate-limits per client (`CF-Connecting-IP`), returning 429 beyond
  the limit. The Clinical API location (`/openmrs/`, REST and FHIR) has its own
  API limits: 100 r/s sustained, `burst=300 nodelay`, 150 concurrent
  connections. O3 browser pages keep 40 r/s, `burst=80`, 60 connections. The
  API location's `proxy_read_timeout` is 180s (the 720s value is the Odoo
  host's).
- `searchRevInclude` over-advertised on 17 resources, and the server rejected
  every one of those `_revinclude` requests with HTTP 400. Cause: when a
  resource provider declares no `@IncludeParam(reverse = true)`, HAPI FHIR 5.7.9
  synthesizes a 39-entry list from every reference search parameter that could
  target the resource. FHIR2 `4.2.0.0.2-SNAPSHOT` removes the synthesized list
  (`DeclaredRevIncludesInterceptor`); the seven resources that declare reverse
  includes (`Encounter`, `Location`, `Medication`, `MedicationRequest`,
  `Observation`, `Patient`, `Practitioner`) keep theirs, which work. The
  published contract describes the corrected surface.

## Resource conformance — first `FHIR-P06` findings (2026-09-23)

The validator diagnostic validated five instances of each supported resource
against base FHIR R4 on release `git-9544e58cc805-20260922T191827Z-4097171`:
55 errors, all in three classes. None is fixed yet; each needs a decision or
an owner beyond a configuration change.

1. **Extensions without published definitions (41 errors).** OpenMRS emits
   `http://fhir.openmrs.org/ext/person-attribute` (with `-type`/`-value`),
   `…/ext/address` (with `#address1`), `…/ext/patient/identifier#location`,
   `…/ext/non-coded-condition` and
   `http://fhir.openmrs.org/R4/StructureDefinition/diagnosis-rank`; SEKMET's own
   `orderexpansion` emits
   `https://sekmet-his.org/fhir/StructureDefinition/service-fulfillment`
   on `MedicationRequest`. No StructureDefinition is published for any of
   them, so a strict validator rejects the resource. Owner of the fix:
   StructureDefinitions for the SEKMET extension (ours to author) and a
   resolvable definition source for the OpenMRS ones.
2. **Vital signs do not meet the R4 vital-signs profiles (13 errors).** R4
   requires vital-sign Observations to conform to the base vital-signs
   profiles. Measured: no `vital-signs` category; no LOINC code on respiratory
   rate (`9279-1`) or oxygen saturation (`2708-6`); blood pressure stored as
   separate systolic and diastolic Observations instead of one `85354-9` panel
   with components; unit `mmHg` is not valid UCUM (`mm[Hg]`); a respiratory
   rate `valueQuantity` without `system`/`code`. These come from concept
   mappings, units and the fhir2 observation model, not from configuration.
3. **Interpretation display (1 error).** fhir2 builds `Coding.display` from the
   OpenMRS enum name (`Critically Low`), not the HL7 display for `LL`
   (`Critical low`). It cannot be corrected in fhir2 alone: the O3 vitals app
   maps `interpretation.coding[0].display` back to its own interpretation
   (`mapFhirInterpretationToObservationInterpretation`), so the server and that
   mapping must change together.

## Read latency

Unresolved. Measurements during authoring suggested roughly 170 ms per
`Observation` record, but were taken on a host at load average 25 across 16
cores. Three causal explanations — page size, database cost and an N+1 cascade
— were each measured and each disproved. Only the load-independent results are
retained: an `Observation` read costs about four database queries, cost is
linear in record count rather than page size, and the Odoo-proxied `Medication`
path is the fastest per record measured. No performance claim may be made from
this profile until it is re-measured on an idle host.

## What this profile does not do

It does not publish a partner API, authorize a credential, select `PROD-C01`,
or permit any external interoperability certification claim without formal
conformance testing and documented evidence.
