# Identity, edge and browser session

## Login and launcher flow

The portal does not collect credentials. Its job is presentation and routing:

```mermaid
sequenceDiagram
  participant B as Browser
  participant P as sekmet.example.org
  participant O as OpenMRS OAuth controller
  participant K as sekmet-auth.example.org
  participant C as sekmet-clinical.example.org
  B->>P: GET /login
  B->>P: GET /login/start
  P->>O: /openmrs/oauth2login
  O-->>B: Authorization request
  B->>K: Realm sekmet credentials
  K-->>P: /login/callback?code&state
  P->>O: OAuth callback
  O-->>B: /apps or validated Clinical returnToUrl
  B->>C: Launch Clinical
```

`/apps` shows each signed-in staff member the applications their collections
grant, and nothing else. The card set is rendered by the Authority middleware
from `contracts/sekmet-iam/applications.json`, joined on each application's
declared Keycloak client id — never on the short `publicClient` label, which
does not match it. An application the person holds a grant for but which is not
enabled in this deployment is shown as unavailable rather than as a dead link,
and an account with no applications is told so explicitly.

`sekmet-50` is the exact union of all active assignable collections, so the hospital
administrator sees every card as a consequence of that rule rather than as a
special case.

Identity comes from the portal's own OIDC session. It previously came from the
OpenMRS session cookie, which is why non-clinical staff — a storekeeper, a
cashier, a lab technician — could not be identified by the launcher at all.
Authentication is therefore separate from authorization: any authenticated staff
member holds a session and sees their launcher, while `operator_allowed()`
continues to gate every `/authority/` route. `/apps` is an authenticated page;
an anonymous visitor is sent to sign in.

The launcher filters navigation and never grants or enforces application
authorization, as `inventory/launcher.lock.json` requires. Keycloak uses the
canonical `sekmet` realm and `sekmet-*` browser clients. Browser-visible
authentication must not expose the inherited `ozone` realm or `openmrs` client.

## Public product overview

`/about` is the unauthenticated bilingual product page in the existing static
portal owner. Its HTML and isolated stylesheet live under
[`deploy/branding/about/`](../../deploy/branding/about). It reuses the canonical
logo, architectural backdrop and shared `i18n.js` language preference. Links
from `/login` and `/apps` make it discoverable; its Sign in link returns to the
existing authentication journey. Legal attribution remains at `/legal_sources`.
No domain API, MFE or integration service is added.

The proxy portal server block serves `/about/index.html` through its exact
`/about` location. The existing runtime collector and Maven input boundary
package/fingerprint both branding and proxy templates into the release distro;
activation serves that release copy, never the moving checkout. D180 and the
About sub-scope
own the page and exact-release browser evidence.

Golden public hostnames, when enabled, route to the same canonical live
application deployment. They do not describe a second isolated stack. The
managed identity contract distinguishes `golden-test` / `sekmettest` technical
diagnostics from `hospital-admin` / `sekmet-50` hospital workflow acceptance;
OpenBao remains the password authority for both. Public product copy exposes
no credentials or operational internals.

## Clinical route facade

Clinical is root-mounted at `sekmet-clinical.example.org`. nginx redirects
the superseded `/openmrs/spa/...` mount to the equivalent root O3 route and
uses one SPA catch-all for present and future O3 pages. It does not enumerate
module subpages or modify OpenMRS/O3 application behavior.

The exact owners are:

- [`ozone/ozone-docker-compose/proxy/default.conf.template`](../../ozone/ozone-docker-compose/proxy/default.conf.template)
  for portal, Clinical and identity ingress;
- [`ozone-frontend-config-sso.json`](../../ozone/ozone/distro/configs/openmrs/frontend_config/ozone-frontend-config-sso.json)
  for the O3 OAuth entrypoint;
- the source-built Authentication OMOD for the sole OpenMRS Core
  authentication scheme, request filter and authentication-session lifecycle;
- the OAuth2 Login OMOD for the one named Keycloak web-scheme adapter, verified
  userinfo/native-role projection, service-account JWT verification, provider
  projection, callback state and logout handoff;
- [`deploy/branding/`](../../deploy/branding) and the Keycloak SEKMET theme for
  visible presentation.

For human identities, the OAuth2 Login adapter performs native user lookup,
role validation and create-or-update projection inside the existing OpenMRS
daemon boundary. Only after that work completes does the HTTP request perform
its sole native user lookup and establish the session. Persistent OpenMRS
objects never cross the asynchronous Hibernate-session boundary. A missing
role or missing final native user fails authentication; the controller logs the
native projection cause instead of mislabelling every failure as an identity
provider rejection. Service-account lookup remains read-only and does not use
the human projection path.

## Sign-in pre-fill

The SEKMET sign-in page on the canonical auth host pre-fills the protected
profile that SEKMET IAM names: `sekmet_signin_autofill_profile` in
`tools/sekmet-access-profiles.sh`, currently `hospital-admin` (`sekmet-50`).
The release wrapper resolves that profile's username and its OpenBao password
(`resolve_signin_autofill`) and passes them to Keycloak as
`SEKMET_DEMO_LOGIN_USERNAME`/`SEKMET_DEMO_LOGIN_PASSWORD`, with
`SEKMET_DEMO_LOGIN_HOST` set to `KEYCLOAK_HOSTNAME`. The login theme
(`sekmet-demo-login.js`) fills the fields only on that host. The password is
therefore readable in the sign-in page's HTML by anyone who opens it; this is
an intentional convenience default for evaluation and demonstration (`DEMO=true`), and a production
hospital should set `DEMO=false` before first production start. No credential is
written into tracked configuration.

## Browser sign-in client scopes

Every SEKMET browser sign-in client carries Keycloak's `basic` client scope,
which puts the `sub` claim into its tokens; the SEKMET Authority portal
identifies its delegated IAM actor by it (HIS-0020 D220). Keycloak applies a
client's `defaultClientScopes` only when the client is created, so the realm
seed owns it for a cold import and `tools/reconcile-sekmet-identity.sh`
assigns and reads it back on the retained `sekmet-authority` client.

## Session cookie contract

There is exactly one public OpenMRS `JSESSIONID`:

- `Domain=.example.org`;
- `Path=/`;
- `HttpOnly`, `Secure`, `SameSite=Strict`;
- no persistent lifetime: it is a browser-session cookie.

The OAuth controller lives below `/openmrs`, while the public callback is
`/login/callback`. nginx therefore normalizes every OpenMRS session cookie to
the shared public scope. Clinical document responses expire the historical
host-only `/openmrs` cookie before O3 requests its session; otherwise the
longer-path anonymous cookie can outrank the authenticated cookie and make O3
appear intermittently logged out.

Keycloak's identity session is separate and may persist after the OpenMRS
browser-session cookie is gone. It can silently establish a new application
session, but it does not make the OpenMRS cookie persistent. Remember Me and
realm/session lifetimes are not part of the facade.

The separate `__Host-sekmet-authority` cookie is only an opaque handle for an
in-memory Authority operator session. The portal keeps the verified Keycloak
subject there, not in the cookie, and checks current Keycloak roles before an
IAM write. A request-local UUID correlation and signed
`X-Sekmet-Delegation` header bind each Admin REST mutation to that human.
Keycloak verifies the assertion inside its source-built native event-store
provider and records the human in the original Admin Event details while the
API actor remains the Authority service account. Neither the browser cookie
nor an O3 session carries the service token, client secret or assertion.

Golden hostnames, when enabled, route to the same accepted canonical live
deployment and preserve this cookie contract. They do not create another
application stack, realm or credential owner. Use normal fresh browser
profiles for independent verification sessions.

## Return target and language

`returnToUrl` is the sole return-target name. O3 supplies its initial same-origin
route to `/login/start`; the OAuth controller stores only a normalized relative
path in the server session and resolves it against the configured HTTPS
Clinical origin. Absolute, protocol-relative, traversal, encoded-separator,
backslash and control-character targets are rejected. Portal login without a
target ends at `/apps`; a valid direct Clinical deep link returns to its exact
path.

The portal owns `sekmet-language` (`en` or `ar`) on `.example.org`. The edge
adapts it to native boundaries: `Accept-Language`, Keycloak `kc_locale`,
OpenMRS locale, Odoo `en_US`/`ar_001` and SENAITE `I18N_LANGUAGE`. This is an
adapter at ingress, not a new language service. Because the canonical cookie
name is hyphenated, nginx reads it from the native `Cookie` header and accepts
only exact `en` or `ar`; `$cookie_sekmet_language` would address a different,
prohibited underscore name and must not be used as an alias.

## Public identity restrictions

Only the canonical realm protocol and Keycloak static resources are public.
The admin console, master realm, health and metrics stay internal. Unknown TLS
hosts are rejected. Browser traffic must not call vendor telemetry, remote
fonts or unrelated public services. The pinned Keycloak theme uses its native
`contentHashPattern` contract and a SHA-256-prefixed branding filename. A
changed source-built stylesheet therefore receives a new public resource URL
without disabling production caching or introducing another theme loader.

## Edge behaviour contract

The edge is one nginx instance rendered from
`ozone/ozone-docker-compose/proxy/default.conf.template`, with
`deploy/branding/nginx-locations.conf` included into every public server block.
The public host mappings include portal, O3, Keycloak, Odoo, SENAITE,
Superset and the enabled Orthanc radiology surface; the exact mapping belongs
to [the edge contract](../../deploy/EDGE_CONTRACT.md). A change here affects all of them at once, so validate any edit by
rendering the template with `envsubst` restricted to the declared variable list
and running `nginx -t` before shipping. Bare `envsubst` also substitutes
nginx's own `$http_*` variables and produces misleading `map` errors.

### Error bodies belong to the upstream

`proxy_intercept_errors` is **off by default** and opted into per location. It
was previously on for every server block, which meant nginx replaced the body
of every upstream 403, 404, 500, 502, 503 and 504 with a branded HTML page. A
FHIR `OperationOutcome` became markup no FHIR client can parse, and the same
applied to OpenMRS REST, Odoo JSON-RPC, SENAITE and Superset. Keycloak escaped
only because 401 was never in the `error_page` list.

Opt in with `proxy_intercept_errors on;` inside a location whose reader is a
browser. Never set it in a server block that also serves an API. Today the
portal's `/apps` and `/authority/` and the O3 shell's `location /` opt in; the
sibling `location /openmrs/` deliberately does not, because it carries the REST
and FHIR APIs.

The `error_page` rules remain global and still brand nginx's own responses —
the module denials and the Keycloak catch-all — which only a browser reads.

### Limits

`limit_req` and `limit_conn` key on `$client_ip`, never `$remote_addr`. Behind
Cloudflare every request arrives from an edge address, so limiting on
`$remote_addr` would throttle the entire estate as a single client.
`$client_ip` is mapped from `CF-Connecting-IP` and falls back to
`$remote_addr`.

Current settings are 40r/s with `burst=80 nodelay` and 60 concurrent
connections per client, returning 429 beyond that. The burst exists to absorb
the request fan-out of an O3 chart load. These numbers have not been validated
against real clinical traffic; if O3 starts returning 429 under normal use the
burst is the first thing to raise.

The Clinical API location `/openmrs/` (OpenMRS REST and FHIR) overrides those
browser limits with its own zone, `srx_api_req`: 100r/s sustained,
`burst=300 nodelay` and 150 concurrent connections per client. API clients —
FHIR partners paging Bundles and fetching in parallel — would otherwise be
throttled by limits sized for one browser session. A `limit_req` or
`limit_conn` inside a location replaces the server-level one there, so the O3
shell and every other location keep the browser limits.

### Upstream resolution

Upstreams are addressed through variables (`set $openmrs openmrs:8080;`) so
nginx can start before they exist. A resolver is **already configured**, in
`nginx.conf` line 29: `resolver 127.0.0.11 valid=30s;`. Do not add another.
nginx rejects a duplicate `resolver` in the same context with
`"resolver" directive is duplicate`, and because that is a startup failure the
proxy crash-loops rather than degrading — every public hostname goes down at
once.

This happened on 2026-09-21. A second resolver was added to
`default.conf.template` on the mistaken premise that none existed, and the
proxy restarted 18 times before it was removed.

The "recreating an upstream requires restarting the proxy" behaviour therefore
has some other cause, still unidentified. It is not a missing resolver.

### Validating an edge change

`nginx -t` against the rendered template **alone is not sufficient** and was
what let the duplicate resolver through. The template is only one of several
files nginx loads: `nginx.conf` supplies the http context, and `zz-*.conf`
files are mounted into `conf.d/` beside the rendered `default.conf`. A
directive that is valid in isolation can still collide with one of those.

A valid check renders the template and runs `nginx -t` with the project's own
`nginx.conf` and every `zz-*.conf` in place, not the stock image defaults.
Restrict `envsubst` to the declared variable list, or it also substitutes
nginx's own `$http_*` variables and reports misleading `map` errors.

### A second, dead proxy template

`ozone/ozone-docker-compose/bundled-docker/proxy/default.conf.template` exists
and is **not deployed**. `tools/collect-runtime-artifacts.sh` line 86 copies
`ozone/ozone-docker-compose/proxy/default.conf.template` into the distro. The
bundled-docker copy is 170 lines against the live template's 362 and is
inherited from upstream. Editing it changes nothing at runtime.

### Public paths go through the Authentication facade whitelist

The Authentication OMOD owns which URLs may be reached unauthenticated.
`AuthenticationFilter` issues the OpenMRS core challenge unless the request
matches a pattern in `authentication.whiteList`
(`AuthenticationConfig.WHITE_LIST`), which is comma-separated and evaluated by
Spring `AntPathMatcher` against both `servletPath` and the contextualised
request URI. A pattern starting with `*` is prefixed with `/**/`.

This is the only place to make a path public. The OAuth2 Login OMOD supplies
only the challenge URL through `KeycloakOAuth2WebAuthenticationScheme`; it owns
no path policy, so a 401 carrying `location: /openmrs/oauth2login` means the
whitelist did not match, not that the OAuth module rejected anything.

FHIR capability discovery is whitelisted because it is public by upstream
design — the fhir2 module exempts `/metadata` and `/.well-known` in both its
own filter and its interceptor, and core simply challenges first. FHIR clients
read the `CapabilityStatement` before obtaining a token, so leaving it
authenticated makes the server undiscoverable.

**The whitelist is only read if the config cache is off.**
`AuthenticationConfig.isConfigurationCacheEnabled()` defaults to `true`, and
`getConfig()` then holds a static `Properties` captured on first access:

```java
if (config == null) {
    config = getPropertiesWithPrefix(Context.getRuntimeProperties(), PREFIX, false);
}
```

On this deployment that Context copy carries no `authentication.*` keys at
request time, so the cached configuration is empty and every `whiteList`
entry is silently ignored — no error, no log. (The first diagnosis, "captured
before runtime properties were populated", was wrong: Authentication
`2.3.0.0.1` read `Context.getRuntimeProperties()` late, per request, and was
measured on 2026-09-22 still ignoring the whitelist.) Measured on 2026-09-21: `authentication.whiteList` was present and
correct in `openmrs-runtime.properties`, the module was loaded, and no pattern
matched. `/ws/fhir2/R4/metadata` still returned 401 and `/openmrs/.well-known/`
still redirected, both of which are exactly what an empty config produces,
because `getNonRedirectUrls()` appends `/ws/**/*` in code regardless of
configuration.

**Do not set `authentication.settings.cached=false`.** It makes the
Authentication filter the single active gate, and `DelegatingAuthenticationScheme`
then resolves exactly one primary scheme. Measured on 2026-09-21 across three
releases: with no scheme named, bearer tokens return 401 (the EIP routes
failed); naming `keycloak` restores bearer but rejects basic, which
`eip-openmrs-senaite` and `wait-openmrs-initialization.sh` still use. No
single-primary configuration serves every current caller. The empty cached
configuration is therefore load-bearing for the scheme.

Authentication `2.3.0.0.3` separates the two: `getWhiteList()` adds
`authentication.whiteList` from the runtime-properties file (the same source
`reloadConfigFromRuntimeProperties` uses) to whatever the cached
configuration holds, caching it once read, while every scheme property stays
as captured. It must add rather than fall back: the oauth2login activator
writes `/oauth2login,/oauth2logout` into that configuration at startup. In
`2.3.0.0.2` the file was read only when the configuration was empty, so it was
never read. Path
policy becomes effective; authentication behaviour does not change.
Expected matrix: bearer 200, basic 200, unauthenticated `/metadata` 200.

**Setting a camelCase property.** `OMRS_EXTRA_*` lowercases its key —
`startup-init.sh` runs `tr [:upper:] [:lower:]` — so no `OMRS_EXTRA_` variable
can express `authentication.whiteList`. `OMRS_RAW_PROPERTIES` carries verbatim
`key=value` lines for that case, and deliberately does not start with
`OMRS_EXTRA_` so the lowercasing loop does not consume it.

### Known remaining deficiencies

- **Timeouts are inconsistent per route.** Odoo sets 720s, Superset 300s and
  the Clinical `location /openmrs/` (REST and FHIR) 180s, because a bare FHIR
  `Medication` search measured 50s, within 10s of nginx's 60s default. Every
  other block still inherits that default.
- **Module denial is a path denylist.** Five `return 404` regexes block
  `billing` and `stockmanagement` on the O3 host. This is authorization
  expressed as path matching; any alternate route to the same module bypasses
  it.
- **`server_tokens` is not set**, so the nginx version is advertised.
- **No request-body size differentiation.** `client_max_body_size` is one
  global value for browser uploads and API calls alike.

## Managed access profiles

The only managed-account assignment owner is the existing profile seeder.
`golden-test` provisions `sekmettest` as maximum technical Golden diagnostics;
`hospital-admin` provisions `sekmet-50` for hospital operations without local
identity, module, deployment, SQL/database or technical-security authority.

The exhaustive source-derived Keycloak and native OpenMRS, Odoo, SENAITE,
Superset and Orthanc mapping is [SEKMET managed access
profiles](sekmet-managed-access-profiles.md). Application-native roles and
permissions remain authoritative; the ledger and read-only verifier expose
their effective projection and do not create another assignment path.
