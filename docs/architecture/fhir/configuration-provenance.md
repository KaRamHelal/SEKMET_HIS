# FHIR configuration provenance

Where each value the FHIR boundary emits actually comes from. Recorded because
every one of them cost a source-and-runtime trace to find, and none of them
lives in application code.

Owning plan: HIS-0022. The boundary itself is described in
[clinical exchange profile](clinical-exchange-profile.md).

## Where each of these values comes from

Recorded because every one of them cost a source-and-runtime trace to find.
None of these values is in application code.

| Emitted value | Stored in | Seeded by | Resolved by |
| --- | --- | --- | --- |
| `Coding.system` for a concept mapping | `fhir_concept_source.url` | Initializer domain `fhirconceptsources` | `ConceptTranslatorImpl.getSourceUrl()` reading `FhirConceptSource.getUrl()` |
| `Patient.identifier.system` | `fhir_patient_identifier_system.url` | Initializer domain `fhirpatientidentifiersystems` | the patient identifier translator |
| Default and maximum page size | `fhir2.paging.default`, `fhir2.paging.maximum` global properties | `initializer_config/globalproperties/fhir2-paging-props.xml` | `SearchQueryBundleProvider.preferredPageSize()`, whose own fallback is 10 |
| Server base in `CapabilityStatement` (including every `operation.definition` canonical) | `fhir2.uriPrefix` global property | `initializer_config/globalproperties/fhir2-uri-prefix-props.xml` (`${OPENMRS_PUBLIC_URL}/openmrs/ws/fhir2`, rendered by env-substitution) | `OpenmrsFhirAddressStrategy.determineServerBase()`, checked before any forwarded header |

`FhirConstants.SNOMED_SYSTEM_URI` exists in the module and holds the correct
value without a trailing slash, but **it is not what gets emitted** — the
database row wins. Editing the constant would change nothing. This is the
specific trap that cost the most time.

Initializer directory names are the `Domain` enum constant lowercased with
underscores removed (`Domain.java`: `name().replace("_", "").toLowerCase()`),
so `FHIR_PATIENT_IDENTIFIER_SYSTEMS` becomes `fhirpatientidentifiersystems`.
Its CSV contract is `Uuid, Void/Retire, Patient identifier type, Url`, where
the identifier type is resolved by UUID first and then by name.

To re-measure the live boundary, obtain a token from the `sekmet` realm with
the `eip` client using the secret in the OpenBao materialization at
`/run/srx-his/secrets/application.env`, then `GET` the base URL's `/metadata`.
The realm is `sekmet`, not `ozone`.


## Why `/metadata` returns 401, and what it would take to change

The fhir2 module **intends** `/metadata` and `/.well-known` to be publicly
readable. It exempts them twice, in
`omod/.../web/authentication/RequireAuthenticationInterceptor.java` and again
in `omod/.../web/filter/AuthenticationFilter.java`, and registers that filter
across `/ws/fhir2/*`. Our 401 is therefore a local deviation from upstream
intent, not a deliberate posture.

The 401 is **not** the edge. A request issued from inside the proxy container
straight to `http://openmrs:8080/openmrs/ws/fhir2/R4/metadata` returns 401 as
well. The response carries the tell:

```
HTTP/2 401
location: /openmrs/oauth2login
```

A 401 with a `Location` is OpenMRS core challenging an unauthenticated request
and taking the redirect target from the configured `WebAuthenticationScheme`.
That is `KeycloakOAuth2WebAuthenticationScheme.getChallengeUrl()` in
`openmrs-module-oauth2login`, which returns `/oauth2login`. Core issues the
challenge before module filters run, so fhir2's exemption never gets a chance.

`openmrs-module-oauth2login` only supplies the challenge URL; it registers
just `oauth2-logout-filter` on `/*` and owns no path policy.

**The path policy belongs to the SEKMET facade.** Per the clinical route facade,
the source-built Authentication OMOD owns "the sole OpenMRS Core authentication
scheme, request filter and authentication-session lifecycle". Its
`AuthenticationFilter` line 156 issues the challenge only when the request
matches no pattern in `authentication.whiteList`
(`AuthenticationConfig.WHITE_LIST`). That list is **empty in this deployment**,
which is the whole cause. Patterns are Spring `AntPathMatcher`, evaluated
against both `servletPath` and the contextualised request URI, and a pattern
starting with `*` is prefixed with `/**/`.

So this is configuration, not a module change. One wrinkle: the property is
camelCase, and `OMRS_EXTRA_*` lowercases its key
(`startup-init.sh`: `tr [:upper:] [:lower:]`), so no `OMRS_EXTRA_` variable can
express `authentication.whiteList`. `OMRS_RAW_PROPERTIES` exists for exactly
that case and passes verbatim `key=value` lines through.

### Delivered without changing the scheme

Setting `authentication.settings.cached=false` does make the whitelist
readable, but it also hands the Context scheme to the framework, which then
rejects either bearer or basic callers (see
[identity edge and session](../identity-edge-and-session.md)). Authentication
`2.3.0.0.3` instead reads only `authentication.whiteList` from the
runtime-properties file, adding it to the entries the oauth2login activator
sets in code. `2.3.0.0.1` read Context runtime properties, which carry no
`authentication.*` keys here. `2.3.0.0.2` read the file only when the
configured whitelist was empty, and the activator's entries meant it never was.
Neither version had any effect when deployed. The whitelist in `docker-compose-openmrs.yml` `OMRS_RAW_PROPERTIES`
therefore takes effect with the scheme untouched.

## Why the statement advertised `openmrs:8080`

HAPI FHIR 5.7.9 caches the generated `CapabilityStatement` per server
(`ConformanceMethodBinding`, 60s TTL) and re-patches only the top-level URL
per request. Nested `operation.definition` canonicals keep the host of
whichever request last rebuilt it. The EIP clients reach
`http://openmrs:8080` directly at startup (HAPI client
`ServerValidationModeEnum.ONCE`), so they usually win after a restart and
external callers were shown unresolvable internal URLs. Proven on 2026-09-22:
a `Cache-Control: no-cache` read from inside the Docker network produced
internal canonicals; the same read through the public host produced public
ones. `fhir2.uriPrefix` makes every caller build the same public base.

## Upstream survey, 2026-09-21

Searched `openmrs` and `ozone-his` for ready implementations rather than
building:

- **`openmrs-module-smartonfhir`** — SMART App Launch for OpenMRS and fhir2,
  **using Keycloak as its default authorization server**, which is this
  deployment's setup. It serves `/.well-known/smart-configuration` through
  `SmartForwardingFilter` and `SmartAuthenticationFilter`. It contains no
  `CapabilityStatement` code, which matters: SMART discovery lives at
  `.well-known`, not in `CapabilityStatement.rest.security`. That is why fhir2
  exempts that path. Adopting it is the ready answer to the discovery gap and
  is a trigger-1 decision, not an implementation.
- **`openmrs-module-oauth2`** — "Secures FHIR APIs using OAuth2 protocol",
  last updated 2021-07-02. Reference only; four years stale.
- **No sandbox, synthetic-data service or partner integration kit** exists in
  either organization. `FHIR-P04` and `FHIR-P05` have no upstream shortcut and
  would be built.

This deployment currently returns 302 for `/.well-known/smart-configuration`,
consistent with no module serving it.
