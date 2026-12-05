# FHIR Proxy Module

An OpenMRS module that authenticates and delegates the canonical FHIR POST
`_search` requests for `ChargeItemDefinition`, `InventoryItem` and `Invoice` to
the internal `fhir-odoo` API using server-owned basic authentication.

## Configuration
The module reads the configuration from a properties file named `config.properties` in a directory named `fhirproxy` 
which is located in the application data directory, below is an example configuration file.
```
external.api.enabled=true
base.url=http://your-fhirserver/fhir/R4
username=test-user
password=test-password
```
#### Configuration Properties
`external.api.enabled`: When set to true, the module delegates only form-encoded
`POST /ChargeItemDefinition/_search`, `POST /InventoryItem/_search` and
`POST /Invoice/_search` requests. GET, read-by-id, non-search and non-form
requests are rejected rather than treated as compatibility aliases. Invoice
lookup by logical ID uses the canonical `_id` form field on `_search`.

`base.url`: The root URL for the external FHIR API

`username`: The username to authenticate to the external FHIR API

`password`: The password to authenticate to the external FHIR API

`connect.timeout.millis`: Exact outbound connection timeout. SEKMET requires
10,000 milliseconds.

`request.timeout.millis`: Exact outbound response timeout. SEKMET requires
30,000 milliseconds. Any other transport or admission value fails module
startup.

`max.concurrent.requests`: Exact process-wide admission ceiling. SEKMET uses 4.

`requests.per.minute` and `request.burst`: Exact process-wide token-bucket
policy. SEKMET uses 60 requests per minute with burst 10. Rejected requests are
FHIR OperationOutcome responses and never reach `fhir-odoo`.
#### Global Properties
`fhirproxy.charge.item.definition.privileges`: Comma separated list of privileges required to manage charge item 
definition FHIR resource, when the  external API is enabled

`fhirproxy.inventory.item.privileges`: Comma separated list of privileges required to manage item inventory FHIR 
resource when the external API is enabled

`fhirproxy.invoice.privileges`: Comma separated list of privileges required to
read the authoritative Odoo Invoice projection when the external API is enabled
#### NOTE

The public caller must already be authenticated by OpenMRS and hold the
configured resource privileges. The assembled Authentication 2.3.0 module
declares awareness of FHIR Proxy so the Authentication 2.3.0 filter executes
before the FHIR Proxy filter. This reverse load declaration is required because
OpenMRS prepends filter mappings from later-loaded modules; making FHIR Proxy
require Authentication would invert the request filters and leave OAuth bearer
service accounts unauthenticated at proxy interception. FHIR Proxy still
requires Initializer 2.12.0 and validates all three release-owned privilege
properties after Initializer has created them; a missing property fails module
startup. External API credentials never leave the server and request bodies are
not logged. The proxy forwards the servlet's parsed form values across its
internal dispatch, re-encoding every value once and preserving repeated
parameters; it never rereads an already-consumed request stream. Encoded form
bodies above 8 KiB are rejected. Only `Cache-Control`,
`Pragma`, `Content-Type` and a bounded `X-Request-ID` may cross back through the
proxy; cookies, server disclosure and all hop-by-hop headers are removed.

The Maven lifecycle validates the tracked Java and JSON formatting and never
rewrites source during a build. Apply the pinned formatter deliberately before
publication when source changes; an unformatted exact revision fails during
Maven `validate`. Maven-derived files below `target/` are excluded from that
source check so release cache-lineage metadata cannot be mistaken for tracked
module source.

## SRX downstream revision 1.1.0.0.4-SNAPSHOT

Tests also open `java.security` to static mocking.

Earlier SRX changes that remain in effect:

- Tests open `java.util.regex` and `java.net` to PowerMock/Mockito static mocking on Java 17.
- PowerMock no longer redefines JDK XML packages in the API and OMOD tests (`java.xml` module access).
- The proxy forwards only the form body of a delegated `_search`: URL query parameters, such as the `_summary=data` that the O3 fetch client appends to every FHIR URL, are not part of the contract and are not passed to the external API (HIS-0025-D-35).
