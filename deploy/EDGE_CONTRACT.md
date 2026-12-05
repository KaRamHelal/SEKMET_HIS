# SEKMET edge contract

This is the executable-adjacent route contract for the SEKMET reverse proxy.
See [identity, edge, and session architecture](../docs/architecture/identity-edge-and-session.md)
and [Edge routing and TLS](../docs/operations/edge-routing-and-tls.md) for
design and operational procedures.

Nginx (and any optional upstream CDN or reverse proxy such as Cloudflare)
serves browser ingress only. Application, database, cache, FHIR, and EIP
traffic inside the deployment uses the `ozone` Docker network and Compose
service names; internal traffic must never hairpin through public DNS or an
external proxy.

Replace the `example.org` hostnames below with the `*_HOSTNAME` values
configured in your `deploy/site.env`.

| Public host | Origin upstream | Authentication | Required check |
|---|---|---|---|
| `sekmet.example.org` (`SEKMET_PORTAL_HOSTNAME`) | static portal, `openmrs:8080` OAuth controller, `sekmet-authority` (`/authority/`) | Keycloak via `/login/start`, `/login/callback`, and `/logout` | `/login`, `/apps`, `/authority/`, OAuth handoff and callback |
| `sekmet-clinical.example.org` (`O3_HOSTNAME`) | root-mounted `frontend:80`; `/openmrs` backend boundary to `openmrs:8080` | Portal/Keycloak session | O3 shell/module routes (`/`, `/home`, `/patient/...`, `/login/location`), REST/FHIR, and location selection; no public O3 page URL below `/openmrs/spa` |
| `sekmet-auth.example.org` (`KEYCLOAK_HOSTNAME`) | `keycloak:8080` | Keycloak realm `sekmet`; public clients use `sekmet-*` IDs | canonical realm discovery and branded login; inherited realm/client IDs absent |
| `sekmet-erp.example.org` (`ODOO_HOSTNAME`) | `odoo:8069`, events `odoo:8072` | Keycloak/Odoo OIDC | page, static assets, WebSocket |
| `sekmet-lims.example.org` (`SENAITE_HOSTNAME`) | `senaite:8080` | Keycloak/SENAITE OIDC | HTTPS `VirtualHostBase` and lab workflow |
| `sekmet-pacs.example.org` (`ORTHANC_HOSTNAME`) | `orthanc:8042` | Orthanc Keycloak integration (`orthanc-auth-service`) | UI/API and imaging workflow |
| `sekmet-analytics.example.org` (`SUPERSET_HOSTNAME`) | `superset:8088` | Keycloak/Superset OIDC | page, health, SSO, and versioned dashboards |

`ENABLE_ORTHANC` defaults to `true`, enabling the `sekmet-pacs` client, public
PACS route, Orthanc services, and `eip-openmrs-orthanc`. Setting
`ENABLE_ORTHANC=false` in `deploy/site.env` omits PACS containers, proxy
routing, and Orthanc gates cleanly on hosts that do not require radiology PACS.

Verify your TLS certificate SANs and expiry before enabling any hostname.
Unknown TLS hostnames and unconfigured aliases are rejected by the default
nginx virtual host.

Internal-only services — including `keycloak:8080` token/user-info/cert calls,
`openmrs:8080`, `fhir-odoo:8080`, all EIP routes, MariaDB, PostgreSQL, Redis,
Kafka, Flink, and Loki — are never published on public ingress.

The public identity host exposes `/realms/sekmet/` and `/resources/` only.
`/admin/`, `/realms/master/`, health, and metrics are intentionally unavailable
on public ingress; administrative automation reaches `http://keycloak:8080` on
the internal Compose network. The portal callback and Clinical API boundary
normalize OpenMRS's `JSESSIONID` to one `Domain=${SEKMET_COOKIE_DOMAIN}`,
`Path=/` cookie because OAuth state starts under `/openmrs` while the public
callback is `/login/callback`. Clinical document responses expire any prior
host-only `/openmrs` cookie before O3 starts its session request. Portal login
without a return target redirects to `https://${SEKMET_PORTAL_HOSTNAME}/apps`.
Direct Clinical entry carries a validated relative `returnToUrl` across the
server-side OAuth session and resolves it against the configured Clinical
origin.

A normal browser journey may contact only the portal, identity, Clinical, ERP,
LIMS, PACS, and Analytics hostnames in the table above. Published frontend
assets must not initiate vendor telemetry, remote-font, or other third-party
requests; license and source attributions remain consolidated at the portal's
`/legal_sources` page.

## TLS and edge provisioning

Place your origin TLS certificate and private key at
`deploy/tls/sekmet-origin.crt` and `deploy/tls/sekmet-origin.key` (mode `0600`,
gitignored — never committed). For local evaluation, you may generate a
self-signed SAN certificate covering the hostnames configured in
`deploy/site.env` (`*_HOSTNAME`); for production, use Let's Encrypt, an
internal hospital PKI certificate, or your reverse proxy/CDN's origin
certificate.
