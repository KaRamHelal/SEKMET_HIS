# Edge routing and TLS

## Boundary

The built-in nginx proxy (and any optional upstream CDN or reverse proxy)
publishes browser ingress only. Application-to-application, database, cache,
FHIR, EIP, and identity administration traffic stays on the internal Docker
Compose network. No internal service should call a configured public hostname
to reach another service.

[`deploy/EDGE_CONTRACT.md`](../../deploy/EDGE_CONTRACT.md) defines the exact
public host-to-upstream table. The supported SEKMET surfaces are portal
(including `/authority/`), identity, Clinical, ERP, Laboratory, Radiology
(PACS), and Analytics. PACS is enabled by default (`ENABLE_ORTHANC=true`) and
can be disabled in `deploy/site.env` when not needed.

## Hostnames and TLS certificates

Configure your deployment hostnames, `SEKMET_COOKIE_DOMAIN`, and `SERVER_SCHEME`
in gitignored `deploy/site.env` (copied from
[`deploy/site.env.example`](../../deploy/site.env.example)).

When `SERVER_SCHEME=https` (the default), `deploy/srx-compose.sh build`
requires a TLS certificate and private key in the primary checkout at:

- `deploy/tls/sekmet-origin.crt` — PEM certificate (and chain) whose SAN set
  covers every enabled `*_HOSTNAME` configured in `deploy/site.env`
- `deploy/tls/sekmet-origin.key` — PEM private key, mode `0600` (gitignored;
  never commit private keys)

You may provision this certificate from Let's Encrypt, an institutional/hospital
PKI, a commercial CA, a CDN origin CA, or a self-signed SAN certificate for
local evaluation. Changing DNS alone does not create a route: the TLS
certificate SANs and nginx `server_name` configuration (rendered from
`deploy/site.env` / `deploy/golden.env`) must agree. Unknown TLS hostnames are
rejected by the default nginx server block.

## Optional CDN or external reverse proxy (e.g., Cloudflare)

SEKMET runs directly behind its own nginx ingress on ports 80/443 without
requiring any third-party CDN. If your organization places Cloudflare or
another reverse proxy/CDN in front of the nginx origin:

- Configure DNS records for every enabled public hostname in `deploy/site.env`.
- Use **Full (strict)** TLS termination between the proxy/CDN and nginx so the
  origin certificate is validated end to end.
- Disable CDN browser RUM/telemetry injection on SEKMET hosts.
- Set Browser Cache TTL to **Respect existing headers** (`0`): O3 serves chunks
  at stable URLs with `no-cache`, so forcing a fixed browser TTL causes
  returning staff to run stale frontend bundles after a release.
- Never route internal service-to-service, database, EIP, or Analytics traffic
  through the external proxy or CDN.

## Nginx origin proxy

`deploy/compose/docker-compose-proxy.yml` is the sole public ingress owner. Its
rendered nginx configuration owns:

- HTTP-to-HTTPS redirection and unknown-host rejection;
- `/login`, `/apps`, `/authority/`, OAuth callback, and coordinated logout;
- root-mounted O3 plus redirects from legacy `/openmrs/spa` paths;
- the OpenMRS REST/FHIR boundary and canonical shared session cookie scope;
- the Keycloak `/realms/sekmet/` and `/resources/` allow-list (blocking
  `/admin/`, `/realms/master/`, health, and metrics publicly);
- Odoo HTTP/WebSocket events (`odoo:8072`), SENAITE `VirtualHostBase`,
  Orthanc PACS, and Superset routes;
- language adaptation and external-resource CSP policy.

Nginx resolves upstream container addresses at startup. Restart the proxy after
recreating an upstream container (the release lifecycle does this
automatically); a `502` after an upstream recreation can indicate a stale nginx
upstream address even when the new container is healthy.

The Clinical O3 server compresses eligible text assets at nginx and emits
`Vary: Accept-Encoding`, omitting `Cache-Control: no-transform` on the frontend
asset location so nginx's gzip filter stays active. The PACS proxy follows the
same origin-owned compression rule for its viewer JavaScript and CSS assets.
Clinical REST/FHIR endpoints remain outside the compression block, and other
published applications keep their `no-transform` policy.

Inspect the active rendered Compose proxy configuration at any time with:

```bash
bash deploy/srx-compose.sh config
```

## Verification order

1. Resolve public DNS for every enabled hostname and inspect
   `deploy/tls/sekmet-origin.crt` SANs and expiry.
2. Render Compose through `bash deploy/srx-compose.sh config` and confirm the
   intended proxy routes and hostnames.
3. Verify public assets return their expected `Content-Type`, not a generic SPA
   HTML fallback for JSON, JavaScript, SVG, or WebP.
4. Follow login redirects and confirm only configured SEKMET hosts appear.
5. Verify Keycloak `/admin/`, `/realms/master/`, health, and metrics are
   rejected on public ingress.
6. Use Chrome DevTools in a fresh profile to inspect cookies, network requests,
   and rendered routes across all enabled surfaces.

Distinguish transient connectivity errors from repeatable redirect or cookie
defects by inspecting recorded redirects, response headers, and cookie metadata
rather than page-load timing alone.
