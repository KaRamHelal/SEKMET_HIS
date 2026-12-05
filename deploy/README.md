# `deploy/` — Stack Composition and Deployment Control

This directory overlays SEKMET's source-built services, secret control plane,
and release orchestration onto upstream Ozone's Compose definitions (kept under
`ozone/ozone-docker-compose/`).

For complete procedures and flag references, see:

- [Build & deployment flags reference](../docs/BUILD_AND_DEPLOY_FLAGS.md)
- [Build, release and deployment](../docs/operations/vps-build-release-deploy.md)
- [OpenBao deployment-secret operations](../docs/operations/openbao-deployment-secrets.md)
- [Persistent state, seeding and recovery](../docs/operations/persistent-state-seeding-and-recovery.md)
- [Edge routing and TLS](../docs/operations/edge-routing-and-tls.md)
- [Troubleshooting and known gotchas](../docs/operations/troubleshooting-gotchas.md)

## Layout

| Path | Responsibility |
|---|---|
| `srx-compose.sh` | Sole Compose, BuildKit, and release-lifecycle wrapper |
| `golden.env` | Tracked non-secret SEKMET defaults (`TIMEZONE`, `ODOO_ADDONS`, Analytics, PACS, example hostnames) |
| `site.env.example` | Template for gitignored host-specific `deploy/site.env` overrides (`DEMO=false`, real hostnames, `ENABLE_ORTHANC`) |
| `tls/` | Host-provisioned origin TLS certificate (`sekmet-origin.crt`) and private key (`sekmet-origin.key`, mode `0600`, gitignored) |
| `stack-contract.json` | Canonical topology pointers and local build dependency graph |
| `application-component-lock.json` | Authoritative source-to-assembly closure for OpenMRS, O3, Odoo, SENAITE, Orthanc, and Analytics |
| `application-network-policy.json` | Build-unit network owners, dependency classes, and verified direct toolchain artifacts |
| `compose/docker-compose-files.txt` | Ordered Compose file list (dropping `*-sso.yml` and Keycloak only if `ENABLE_SSO=false`) |
| `build/docker-bake.hcl` | BuildKit source DAG and named source contexts |
| `compose/docker-compose-build.yml` | Compose-native build contexts not handled by Bake |
| `compose/docker-compose-build-sso.yml` | SENAITE SSO build overlay |
| `compose/docker-compose-analytics.yml` | Source-built Flink, Kafka Connect, and Superset topology |
| `compose/docker-compose-proxy.yml` | Nginx reverse-proxy and TLS ingress |
| `secrets/`, `secrets-control.sh` | Source-built OpenBao v2.6.1 control plane, static auto-unseal, and `/run` materialization |
| `analytics-postgres-reconcile.sh` | Idempotent Superset and analytics database/role reconciler |
| `env-substitution/`, `restic-compose-backup/` | Config template renderer and scheduled coherent backup container |

## Site configuration and TLS

Copy `deploy/site.env.example` to `deploy/site.env` (gitignored) to configure
your hostnames, `SEKMET_COOKIE_DOMAIN`, `TIMEZONE`, `ENABLE_ORTHANC`, and
production hardening (`DEMO=false`). Place your origin certificate and key at
`deploy/tls/sekmet-origin.crt` and `deploy/tls/sekmet-origin.key` (mode `0600`)
when `SERVER_SCHEME=https`.

Never edit tracked `deploy/golden.env` for host-specific settings: `build`
operates from a clean detached Git worktree and reads `deploy/site.env` and
`deploy/tls/` from the primary checkout root automatically.

Deployment credentials are owned exclusively by OpenBao KV v2 and materialized
transiently to `/run/srx-his/secrets/application.env` (`0600`). On a fresh
host, `sudo bash deploy/srx-compose.sh build --cold` runs `secrets ensure`
automatically to bootstrap OpenBao (respecting `DEMO=true|false`). See
[OpenBao deployment-secret operations](../docs/operations/openbao-deployment-secrets.md)
and [Build & deployment flags reference](../docs/BUILD_AND_DEPLOY_FLAGS.md) for
all subcommands, flags, and environment precedence.

## Operational invariants owned by `deploy/`

### 1. Debezium `server-id` registry

Every Debezium-backed EIP route opens its own MariaDB replication connection
and must present a globally unique `server-id`. A collision silently drops one
connection without an error, causing that route to stop receiving events.

| Consumer | `server-id` | Source | Deployed by default |
|---|---|---|---|
| MariaDB itself | `2` | `docker-compose-common.yml` (`--server-id=2`) | yes |
| `eip-odoo-openmrs` | `27001` | `DEBEZIUM_DB_SERVER_ID` default | yes |
| `eip-openmrs-senaite` | `27002` | `DEBEZIUM_DB_SERVER_ID` default | yes |
| `eip-openmrs-orthanc` | `27003` | `DEBEZIUM_DB_SERVER_ID` default | yes when `ENABLE_ORTHANC=true` |
| `eip-bahmni` | `27555` | historical donor configuration | no — not wired into this stack |
| `openmrs-dbsync` | *(empty)* | must never run here | no |

Allocate from `27004` upward before adding any new Debezium route.

### 2. `eip-home` volume backup policy

`eip-home-odoo`, `eip-home-senaite`, and `eip-home-orthanc` store each route's
`/eip-home/.offsets.txt` and `/eip-home/.history.txt` binlog coordinates (plus
`.senaite-analysis-request.cursor` and `.orthanc-changes-cursor`). Active
Compose services must keep `DEBEZIUM_OFFSET_FILENAME=/eip-home/.offsets.txt`
and `DEBEZIUM_HISTORY_FILENAME=/eip-home/.history.txt`; relative defaults write
to ephemeral container storage and leave the named volumes empty.

These volumes are **stateful and irreplaceable**. Every route runs with
`debezium.snapshotMode=schema_only`, so losing an offset file permanently skips
events emitted before restart rather than backfilling them. The
`restic-compose-backup` container backs up databases, Odoo filestore, SENAITE
blobs, `orthanc-db`, and all three `eip-home-*` volumes in one coherent window.
Always restore databases, application storage, and EIP homes as a single
matched set; never reset offsets or cursors independently.

### 3. MariaDB binlog retention and Debezium compatibility

Binlog retention bounds how long an EIP route can stay offline before its
recorded offset expires from the MariaDB binlog. MariaDB 10.11 does not expire
binlogs automatically unless configured; size retention and disk capacity to
exceed your longest expected route outage.

Do **not** remove `--binlog-annotate-row-events=0` from the MariaDB command in
`docker-compose-common.yml`: it is required for MariaDB/Debezium compatibility.
