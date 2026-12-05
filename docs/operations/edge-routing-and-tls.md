# Edge routing, Cloudflare and TLS

## Boundary

Cloudflare and nginx publish browser ingress only. Application-to-application,
database, cache, FHIR, EIP and identity administration traffic stays on the
Compose network. No internal service should call a `example.org` hostname to
reach another service.

[`deploy/EDGE_CONTRACT.md`](../../deploy/EDGE_CONTRACT.md) is the exact public
host/upstream table. The supported SEKMET surfaces are portal, identity,
Clinical, ERP, Laboratory, Radiology and Analytics. PACS is part of the default
RC3 release. No alternative ERP or LIMS surface is retained.

## Cloudflare

- DNS records point the approved public hosts to the origin and remain proxied.
- SSL mode is Full (strict).
- The origin certificate SAN set covers every approved host, including optional
  PACS if activation is expected without reissue.
- Browser RUM/telemetry is disabled for the SEKMET hosts.
- Browser Cache TTL should be "Respect existing headers" (CDN value `0`). O3 serves
  its chunks at the same URL in every release with `no-cache`; any fixed
  browser TTL makes returning staff run the previous release's frontend until
  it expires.
- Cloudflare is not an internal service discovery or authentication channel.

Changing DNS alone does not create a route. The origin certificate and nginx
`server_name` must agree. Unknown TLS names are rejected by the default server.

Golden is acceptance of one exact release in the sole canonical live
`ozone-docker-compose` deployment. The seven optional `sekmet-his*` names, when
enabled, must route to that same deployment and corresponding application
upstreams. Their DNS/certificate entries do not authorize another application
project, database/network set or isolated proxy. Historical RC1/Golden-v2
18443 relay instructions are retired provenance and must not be executed.
See [release lifecycle](vps-build-release-deploy.md) for deployment procedures.

## nginx

Only `deploy/compose/docker-compose-proxy.yml` publishes project applications.
The generated template owns:

- HTTP-to-HTTPS and unknown-host rejection;
- `/login`, `/apps`, OAuth callback and logout;
- root-mounted O3 plus finite redirects from the superseded SPA mount;
- OpenMRS REST/FHIR boundary and canonical session cookie scope;
- Keycloak realm/resource allow-list;
- Odoo HTTP/events, SENAITE VirtualHostBase and Superset routes;
- language adaptation and external-resource policy.

nginx resolves upstream container addresses at startup. Restart the proxy after
recreating an upstream. A 502 after an upstream recreation can therefore be a
stale nginx address even when the new container is healthy.

The Clinical O3 server compresses eligible text only in its existing frontend
proxy location. nginx owns that transformation at the origin and emits
`Vary: Accept-Encoding`; the O3 server deliberately omits
`Cache-Control: no-transform` because that directive suppresses nginx's own
gzip filter. The PACS proxy follows the same origin-owned rule for its large
viewer JavaScript and CSS assets. Cloudflare transformation is not required.
Clinical REST/FHIR locations remain outside the compression block. Other
published applications retain their existing `no-transform` policy.

The wrapper and current executable composition own supported overlays and
ports. Inspect the canonical release render via `bash deploy/srx-compose.sh config`.

## Verification order

1. Resolve public DNS and inspect the origin certificate SAN/expiry.
2. Render Compose through the wrapper and confirm the intended proxy routes.
3. Verify the public host returns the expected content type, not a generic SPA
   HTML fallback for JSON, JavaScript, SVG or WebP.
4. Follow redirects and confirm only approved SEKMET hosts appear.
5. Verify Keycloak administration/master/health/metrics are rejected publicly.
6. Use direct Chrome to inspect cookies, popups, network requests and rendered
   routes.

Browser failures during unstable connectivity should be distinguished from a
repeatable redirect/cookie defect using recorded redirects, response headers
and cookie metadata rather than page-load timing alone.
