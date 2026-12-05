# SEKMET edge contract

This is the exact executable-adjacent route contract. See the durable
[identity/session architecture](../docs/architecture/identity-edge-and-session.md)
and [edge operations runbook](../docs/operations/edge-routing-and-tls.md) for
design and procedure.

Cloudflare and nginx are browser ingress only. Application, database, cache,
FHIR and EIP traffic inside the deployment uses the `ozone` Docker network and
Compose service names; it must never hairpin through Cloudflare.

| Public host | Origin upstream | Authentication | Required check |
|---|---|---|---|
| `sekmet.example.org` | static portal, `openmrs:8080` OAuth controller | Keycloak via `/login/start`, `/login/callback` and `/logout` | `/login`, `/apps`, OAuth handoff and callback |
| `sekmet-clinical.example.org` | root-mounted `frontend:80`; `/openmrs` backend boundary to `openmrs:8080` | Portal/Keycloak session | clean O3 shell/module routes (`/`, `/home`, `/patient/...`, `/login/location`), REST/FHIR and location selection; no public O3 page URL below `/openmrs/spa` |
| `sekmet-auth.example.org` | `keycloak:8080` | Keycloak realm `sekmet`; public clients use `sekmet-*` IDs | canonical realm discovery and branded login; inherited realm/client IDs absent |
| `sekmet-erp.example.org` | `odoo:8069`, events `odoo:8072` | Keycloak/Odoo OIDC | page, static assets, WebSocket |
| `sekmet-lims.example.org` | `senaite:8080` | Keycloak/SENAITE OIDC | HTTPS VirtualHostBase and lab flow |
| `sekmet-pacs.example.org` | `orthanc:8042` | Orthanc Keycloak integration | UI/API and imaging flow |
| `sekmet-analytics.example.org` | `superset:8088` | Keycloak/Superset OIDC | page, health, SSO and versioned dashboard flow |
| `sekmet-his.example.org` and its `-clinical`, `-auth`, `-erp`, `-lims`, `-pacs`, `-analytics` companions | when enabled, the same canonical live application deployment and corresponding `sekmet*` upstream | same Keycloak realm and OpenBao-backed credentials; normal fresh browser profile | strict TLS, canonical live release receipt and the applicable customer matrix; no second stack |

The canonical RC3 wrapper defaults `ENABLE_ORTHANC=true`, enabling the one
`sekmet-pacs` client, canonical live PACS route, the source-built
Orthanc family and the existing Orthanc/OpenMRS EIP. An explicit false value
keeps PACS DNS, nginx routing and application containers absent for bounded
diagnosis; it is not RC3 or Golden acceptance evidence and does not create a
second activation input.

The recorded certificate covers sixteen approved names, including the seven
optional `sekmet-his*` names. Verify the actual certificate SANs and expiry
before enabling any hostname; SAN presence does not authorize another stack.
traffic.
Unknown TLS names and the
unapproved `sekmet-lis.example.org` name are rejected by the default virtual
host.

Internal-only examples include `keycloak:8080` token/user-info/cert calls,
`openmrs:8080`, `fhir-odoo:8080`, every EIP route, MySQL, PostgreSQL, Redis and
Loki. SENAITE is the sole current LIMS.

The public identity host exposes `/realms/sekmet/` and `/resources/` only.
`/admin/`, `/realms/master/`, health and metrics are intentionally unavailable
through Cloudflare/nginx. Administrative tests use `http://keycloak:8080` on
the Compose network. The portal callback and Clinical API boundary normalize
OpenMRS's `JSESSIONID` to one `Domain=.example.org`, `Path=/` cookie because
the OAuth state begins below `/openmrs` while the public callback is
`/login/callback`. Clinical document responses expire the superseded host-only
`/openmrs` cookie before O3 starts its session request. Portal login without a
return target redirects to `https://sekmet.example.org/apps`. A direct
Clinical entry may carry the canonical `returnToUrl` across the server-side
OAuth session; only a validated relative path is resolved against the
configured Clinical origin.

Golden is acceptance of an exact release in the sole canonical live
`ozone-docker-compose` project. Historical isolated-proxy/18443 relay instructions
are superseded by the baseline register
and [release runbook](../docs/operations/vps-build-release-deploy.md). Retained
historical templates/branches are provenance, not permission to recreate them.

The normal D28 browser journey may contact only the portal, identity, Clinical,
ERP, LIMS and Analytics hostnames in the table. Application-to-application and
application-to-database traffic remains internal. Published frontend assets
must not initiate vendor telemetry, remote-font or other third-party requests;
license/source links remain consolidated at the portal's `/legal_sources` page.

## TLS and edge provisioning

Place your origin TLS certificate and private key at `deploy/tls/sekmet-origin.crt` and `deploy/tls/sekmet-origin.key` (mode `0600`, gitignored — never committed). For local evaluation, you may generate a self-signed SAN certificate covering your configured `BASE_DOMAIN` hostnames; for production, use Let's Encrypt or your DNS/TLS provider's origin certificate.
