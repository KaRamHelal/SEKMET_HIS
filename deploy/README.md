# `deploy/` — running the stack

This file is the executable-adjacent reference for deployment owners and
variables. Durable operational procedure is in the
[VPS build/release runbook](../docs/operations/vps-build-release-deploy.md),
[persistent-state runbook](../docs/operations/persistent-state-seeding-and-recovery.md),
[edge runbook](../docs/operations/edge-routing-and-tls.md) and
[troubleshooting guide](../docs/operations/troubleshooting-gotchas.md).

Phase A5. The topology is Ozone's; this directory adds what it takes to run it
from our own source, plus three pieces of operational state that no imported
repository owns.

## Layout

| Path | What it is |
|---|---|
| `srx-compose.sh` | resolves the compose file set and dispatches to `docker compose` |
| `stack-contract.json` | canonical topology pointers and local build dependency graph |
| `application-component-lock.json` | authoritative source-to-assembly closure for application modules and services |
| `application-network-policy.json` | all build-unit network owners, dependency classes and verified direct toolchain artifacts |
| `compose/docker-compose-files.txt` | the file list — one compose file per line |
| `build/docker-bake.hcl` | optimized source DAG and named source contexts |
| `compose/docker-compose-build.yml` | Compose-native build contexts not handled by Bake |
| `compose/docker-compose-build-sso.yml` | SENAITE's SSO build context; auto-selected by name |
| `compose/docker-compose-analytics.yml` | source-built Flink/Kafka Connect/Superset topology and warm-volume database reconciliation |
| `secrets/`, `secrets-control.sh` | source-built OpenBao control plane, static auto-unseal and boot materialization |
| `analytics-postgres-reconcile.sh` | idempotently provisions Superset and analytics roles/databases on cold or retained PostgreSQL data |
| `env-substitution/`, `restic-compose-backup/` | imported components that happen to be deploy-side |

Ozone's compose files stay exactly as imported under
`ozone/ozone-docker-compose/`. They remain the definition of the topology; we
overlay rather than fork, so a future diff against upstream stays readable.

## Usage

```bash
deploy/srx-compose.sh secrets status
deploy/srx-compose.sh config           # resolve everything without starting it
deploy/srx-compose.sh build            # form, activate, reconcile and prove one ready release
deploy/srx-compose.sh build --build-only # explicit inert candidate; do not activate
deploy/srx-compose.sh build --deployment-test # collect all reachable build/deploy results
deploy/srx-compose.sh deploy-release <id> # select, converge and prove an existing release
deploy/srx-compose.sh deploy-release --deployment-test <id> # same convergence, collective result
deploy/srx-compose.sh release-status   # read the central active release receipt
deploy/srx-compose.sh up -d            # diagnostic only; never completes a release
```

Release manifests live under
`/opt/srx-his-state/releases/<release-id>/manifest.json`; the single active
receipt is `/opt/srx-his-state/live-stack.json`. A scoped build target is a
scheduling hint: the contract adds every other changed unit and all affected
downstream consumers. Unchanged images are reused only when their content input
digest and exact daemon image ID match the active manifest. Each reused image
retains its original source revision, so a release can truthfully contain
components from several revisions. A default build activates the candidate and
runs the complete release-to-ready lifecycle. Only `build --build-only` leaves
the active pointer unchanged.

`--deployment-test` changes failure collection, not the release. Each selected
BuildKit or Compose target is submitted and awaited independently. Convergence
then uses the normal serial owner, executes every step whose prerequisites
passed and records unsafe descendants as blocked by their first failed root.
The D20 verifier similarly completes its independent readback sections. Any
failure or block prevents `ready` and returns nonzero; an all-pass invocation
produces the same acceptance-eligible exact release as the ordinary lifecycle.
The atomic TSV ledger is written under `/opt/srx-his-state/history/` and its
path is emitted as `SRX_DEPLOYMENT_TEST_LEDGER`. The former Orthanc-off retry
mode is retired: test mode never changes `ENABLE_ORTHANC`, retries with a
different topology or forms an incomplete candidate.

`python3 tools/application-component-graph.py check` verifies the locked
application closure before a candidate build. `discover` reports proposed
source and assembly changes without writing, `update-lock` is the explicit
reviewed lock promotion, and `capture-live` records a read-only Compose
observation on the VPS. A live observation never rewrites source authority.

The graph check also runs `python3 tools/audit-application-downloads.py
inventory`. Its build-unit owner set must exactly match `stack-contract.json`;
entrypoints and dependency manifests must be tracked; every observed dependency
manager must be declared; remote application checkouts and unowned direct
downloads are rejected. Ordinary locked package-manager and OS dependencies
remain permitted.

Discovery candidate logs are inspected with
`python3 tools/audit-application-downloads.py discover <log>`. This reports
application-source escapes while allowing dependency resolution. After every
reported owner is pinned and imported, the source-closed confirmation candidate
must pass the same command in `confirm` mode; a public precompiled application
artifact or live source clone then rejects the candidate.

`tools/reconcile-d20-state.sh` stores a VPS-local HMAC receipt over its tracked
helper definitions, OpenBao materialization and relevant active image
IDs. It skips only when that receipt matches and all four helper containers
still show `exited:0`; set `SRX_RECONCILE_FORCE=1` after an out-of-band database
restore or other deliberate retained-state repair. Helper Compose dependencies
remain enabled so an empty deployment starts and health-gates PostgreSQL and
MariaDB before reconciliation.

`tools/reconcile-sekmet-identity.sh` owns the canonical browser identity
boundary. It idempotently renames a retained `ozone` realm to `sekmet` and the
four public clients to their `sekmet-*` names without changing their IDs,
roles or users. It fails closed if both realm names or both forms of a
client coexist. Startup realm import is cold-database initialization only and
does not replace this retained-state reconciliation.

The release lifecycle runs identity reconciliation before the managed-profile
owner. That owner has two exact profiles: `golden-test` preserves the maximum-role
`sekmettest` account, while `hospital-admin` reconciles `sekmet-50` as a
hospital administrator across Clinical, ERP, SENAITE and Analytics. Both
passwords are required from OpenBao. Automatic boot convergence fixes
`SEKMET_TEST_PASSWORD` to `sekmettest` and
`SEKMET_HOSPITAL_ADMIN_PASSWORD` to `sekmet-50`. The latter identity has broad hospital workflow,
configuration and dashboard-author privileges but no software implementation,
runtime, SQL Lab, database, security-role or local-identity administration.
The default release lifecycle runs both profiles as one fail-closed
post-identity gate. `deploy-release` owns that same order for inert candidates,
rollback and adoption before proxy restart and readiness proof. Never
reconstruct the sequence through individual reconciliation commands.

The public Golden demo fixes both username and password to `sekmet-50`; the
Golden test identity fixes both to `sekmettest`. OpenBao derives both from the
canonical managed profiles and converges them with KV-v2 compare-and-set on
boot. There is no password setter, operator input or individual profile repair.
The complete `build` or `deploy-release` lifecycle reconciles both profiles.
The isolated identity page prefills the same OpenBao-backed hospital
credential; the live identity page remains blank.

Both profiles replace their directly assigned realm and managed-client roles
exactly on every run. Passwords are forwarded only through the transient exec
environment, never a command argument or log.

Browser acceptance runs through `tools/run-ozone-e2e.sh`. The VPS deliberately
needs no host Node installation: the helper uses the immutable Playwright 1.59.1
runtime image, the suite's committed Yarn v1 lock and protected named volumes
for Corepack, Yarn archives and `node_modules`. It never runs an unlocked npm
install, and the project prune does not delete those dependency caches.

### Seed data and its prerequisites

Egyptian V2 is the sole active demo dataset. Its OpenMRS generators, Odoo
initializer files and Superset bundle are validated together by
`python3 tools/check-seed-data.py`.

Seed only by explicit operator command after the built distro has been
synchronized and the retained database roles have been reconciled. The runtime
order is: start healthy PostgreSQL, MariaDB and Keycloak; complete OpenMRS
startup and module loading; let Odoo load its checksum-controlled initializer
files; complete analytics migrations and Superset import; bring both EIPs up
with persistent CDC state; then run `tools/seed-egypt-v2.sh --confirm
SEED-EGYPT-V2`. Identity and protected-profile reconciliation remain separate
from patient/demo-data seeding.
`NUMBER_OF_DEMO_PATIENTS` is passed to Spring
as `OPENMRS_DEMO_PATIENTS`; otherwise the application silently falls back to 50.

The `demo-data` service is in the `manual-seed` Compose profile with restart
policy `no`; build, activation, ordinary `up -d`, restart and golden verification
never run it. Its REST endpoint schedules work asynchronously, so a zero exit
status is insufficient evidence. Milestone acceptance
must wait for the configured patient count in MariaDB and inspect the generated
patient/visit/observation content. Existing patient data is never deleted by the
seeder. On a retained database already at or above the target, changing generator
source does not rewrite old patients. Use the separate manual reset only when
replacement has been explicitly chosen; seed never deletes or migrates data.
Verify generation and cross-owner convergence with the read-only
`tools/verify-egypt-v2-runtime.sh`; a failure leaves services and data untouched
for diagnosis.

## What actually runs

`docker-compose-files.txt` is the whole mechanism for adding or removing a
service — the same idea as Ozone's, with repo-root-relative paths because our
file list spans two directories. `-sso.yml` files (and Keycloak) are dropped
unless `ENABLE_SSO=true`. That naming convention is why the SSO build overlay
needs no switch of its own.

The authoritative desired application set is
`deploy/d20-runtime-services.txt`: currently 28 application, infrastructure and
one-shot services plus three reconciliation helpers. SSO is enabled by default;
`ENABLE_SSO=false` is a recovery/debug shape, not the golden topology. Every
application image named by `deploy/local-source-images.txt` is built here:

PACS is part of the default RC3 build, runtime, edge and identity graph. The
canonical wrapper resolves `ENABLE_ORTHANC=true` when the caller does not
provide an override, so the normal commands are sufficient:

```bash
bash deploy/srx-compose.sh build
bash deploy/srx-compose.sh up -d
```

| Built locally | From |
|---|---|
| `openmrs/…-3-backend` | `platform/openmrs-distro-referenceapplication` |
| `openmrs/…-3-frontend` | `platform/openmrs-distro-referenceapplication/frontend` |
| `mekomsolutions/eip-client` | `integration/eip-client` (one image, three application-pair containers) |
| `mekomsolutions/odoo` | `erp/odoo-docker` |
| `mekomsolutions/fhir-odoo` | `integration/fhir-odoo` |
| `mekomsolutions/senaite` / `senaite-sso` | `lab/senaite-docker/{senaite,senaite-sso}` |
| `mekomsolutions/env-substitution` | `deploy/env-substitution` |
| `mekomsolutions/restic-compose-backup` | `deploy/restic-compose-backup/src` |
| `srx-his/analytics` | `analytics/ozone-flink-jobs` plus reactor-built artifacts |
| `srx-his/analytics-connect` | pinned Debezium runtime plus the reactor-built timestamp converter |
| `srx-his/analytics-connect-setup` | `analytics/ozone-flink-jobs/development/setup-connect` |
| `srx-his/superset` | pinned Apache Superset 4.0.1 plus the vendored Mekom/Ozone SSO source and SRX patch series |

### Odoo addon assembly authority

`deploy/golden.env#ODOO_ADDONS` and the conditional Odoo SSO Compose overlay
remain the runtime selection inputs. The existing application component graph
resolves those names through Odoo core, the reviewed `erp/addons` OCA/SRX links,
Maven-delivered initializer/SSO roles and the vendored authentication addons.
Its generated `application-component-lock.json#assemblies.odoo` projection is
the sole machine-readable source-assembly authority; `erp/README.md` is the
generated human view. `erp/addons/README.md` is only a pointer and
`tools/gen-odoo-addons.py` owns physical links, not a competing inventory.

The current contract explicitly selects the complete source-declared dependency
and auto-install closure: 134 unconditional addons plus three conditional SSO
addons. The release lifecycle installs and upgrades that complete selection,
then fails before readiness unless every selected `ir.module.module` record
reads back `installed`. Retained unassembled manifests remain discoverable but
unselected. Run
`python3 tools/application-component-graph.py check` to reject missing,
ambiguous, shadowed, non-installable, unresolved, provenance-incomplete or
stale assembly evidence; use `update-lock` only after reviewing `discover`.

Only OS/runtime infrastructure remains upstream: MariaDB, PostgreSQL, Redis,
Keycloak, Liquibase and the pinned Kafka/Zookeeper runtime images. The exact
runtime render and image identity are enforced by the D20 and provenance gates.

Orthanc, its internal authorization service, complete plugin/viewer family and
`eip-openmrs-orthanc` are enabled in the default RC3 release. An explicit
`ENABLE_ORTHANC=false` remains a supported deployment selection and must omit
Orthanc-specific build, convergence and readiness gates; that selected release
cannot form RC3 or Golden acceptance evidence. SENAITE is the sole current
clinical LIMS; no alternative LIMS containers or routes are retained.

The canonical PACS URL is `https://sekmet-pacs.example.org`. The approved
historical `https://sekmet-his-pacs.example.org` hostname is an accepted route
to that same live Orthanc instance and state, never a second deployment. The
same `sekmet-pacs` Keycloak client accepts both origins. The historical
`sekmet-his.example.org/apps` launcher is served by the live proxy and selects
the accepted PACS hostname; its other paths converge on the canonical portal.
The Orthanc-enabled overlay supplies all launcher and authorization-service
placeholders to the existing env-substitution one-shot. Public DNS records are
managed by the deploying organization for its configured hostnames in
`deploy/site.env`.

Ozone Analytics is active. Superset alone is published at
`sekmet-analytics.example.org`; Flink, Kafka, Kafka Connect, Redis and both
analytics databases stay on Docker DNS. The public route requires proxied
Cloudflare DNS and the exact SAN on the Full-strict origin certificate in
addition to the nginx `server_name` route. Internal analytics communication
must never traverse Cloudflare.

The streaming image declares 15 jobs at parallelism one and uses 20 logical
TaskManager slots; the 4 GiB process memory is allocated to the one TaskManager,
not multiplied by the slot count. Its Docker health is state-aware and requires
all 15 jobs to be RUNNING. Superset web, initialization and worker use the same
source-built release image. Redis DB 0 stores OAuth logout tokens, DB 1 caches,
DB 2 is the Celery broker and DB 3 holds Celery/SQL Lab results under distinct
key prefixes. Scarf telemetry is disabled while npm installs and while Webpack
builds; runtime environment changes alone cannot remove a compiled pixel.

`DISTRO_PATH` is the **built** distro tree — the output of building
`ozone/ozone/distro`, not a source directory. `srx-compose.sh` sources Ozone's
`exportPaths()` to derive the ~28 per-service paths from it rather than
restating them. `config` resolves before that build exists; `up` does not.

---

## Three things this directory owns

None of these are code, and no imported repository is responsible for them.

### 1. Debezium server-id registry

Every Debezium-backed route opens its own MySQL replication connection and
must present a globally unique `server-id`. Nothing enforces this. A collision
does not error — MariaDB drops one of the two connections, and that route
silently stops receiving events.

Defaults, read from each route's `config/application.properties`:

| Consumer | server-id | Source | Deployed by default |
|---|---|---|---|
| MariaDB itself | `2` | `docker-compose-common.yml` `--server-id=2` | yes |
| `eip-odoo-openmrs` | `27001` | `DEBEZIUM_DB_SERVER_ID` default | yes |
| `eip-openmrs-senaite` | `27002` | `DEBEZIUM_DB_SERVER_ID` default | yes |
| `eip-openmrs-orthanc` | `27003` | `DEBEZIUM_DB_SERVER_ID` default | yes when Orthanc is enabled |
| `eip-bahmni` | `27555` | historical donor configuration | no — not wired into this stack |
| `openmrs-dbsync` | *(empty)* | must be set by the operator | **must never run here** |

Allocate from 27004 before adding any route.

`openmrs-dbsync` ships with an *empty* server-id and is a second Debezium
consumer against the same binlog. It is not part of Ozone and must not be wired
in.

`eip-openmrs-orthanc` uses the shared OpenMRS ServiceRequest watcher for signed
Imaging Orders and separately polls Orthanc's native changes feed every ten
seconds. Both directions remain inside the same application-pair EIP.

### 2. `eip-home` volume backup policy

`eip-home-odoo`, `eip-home-senaite` and `eip-home-orthanc` hold each route's `.offsets.txt` and
`.history.txt` — the position in the binlog that route has consumed. The active
Compose routes must set `DEBEZIUM_OFFSET_FILENAME=/eip-home/.offsets.txt` and
`DEBEZIUM_HISTORY_FILENAME=/eip-home/.history.txt`; relative defaults write
below ephemeral `/eip-client` and leave the named volume empty.

These are **stateful and irreplaceable**. Every route runs
`debezium.snapshotMode=schema_only`, which means no historical backfill: a route
that loses its offset file does not re-read from the beginning, it starts from
now, and every event in between is gone permanently.

The `restic-compose-backup` labels cover the databases, Odoo's filestore,
SENAITE blob storage and all three pair homes: `eip-home-odoo`,
`eip-home-senaite` and `eip-home-orthanc`. The backup
stops the SENAITE pair before SENAITE and resumes SENAITE before the pair so
its modified cursor and source state share one snapshot.

The Orthanc pair also stores `.orthanc-changes-cursor` beside its Debezium
files. Its version, Orthanc server identity and last committed sequence must be
backed up and restored with `orthanc-db` and OpenMRS MariaDB; it must never be
independently reset or advanced.

### 3. MariaDB binlog retention

Retention bounds how long a route can be down before its recorded offset falls
off the end of the binlog — past that point the route cannot resume, only
restart from now, with the same permanent gap as above.

MariaDB 10.11 **never expires binlogs by default**, which trades data loss for
unbounded disk growth. `docker-compose-common.yml` sets no expiry. Choose a
value from how long a route may plausibly be down, and size the disk for it.

Do not remove `--binlog-annotate-row-events=0` from the MariaDB command. It is
MariaDB-specific and required for Debezium compatibility. It looks like noise.

---

## Credentials

Ozone's tracked `.env` retains non-secret public/bootstrap configuration but
all deployment credential values are blank. `contracts/deployment-secrets.yaml`
classifies every generated and external key; OpenBao KV v2 is the sole value
authority. `srx-compose.sh` fails closed unless the current document is
materialized mode 0600 below `/run/srx-his/secrets`.

On a fresh host, `bash deploy/srx-compose.sh build --cold` runs `secrets ensure`
automatically to generate a fresh 32-byte static seal key, initialize OpenBao,
create all declared KV v2 secrets and AppRole custody under
`/opt/srx-his-secrets-state/`, and materialize `/run/srx-his/secrets/application.env`.
See [`openbao-deployment-secrets.md`](../docs/operations/openbao-deployment-secrets.md)
for bootstrap, extension, optional offline setup-state capture, and production
hardening (`DEMO=false`). External `MAIL_PASSWORD`, `SMS_TOKEN`, `AWS_*` and
Cloudflare values are empty by default and never randomly generated.

## Still open before go-live

- Real hostnames. `HOST_NAME=${HOST_IP_ADDRESS:-localhost}` does not survive a
  multi-machine or externally-reachable deployment.
- Backup destination: local path or S3. Decide before real data exists — a
  restore nobody has tested is not a backup.
- The concept/metadata UUIDs the EIP routes hardcode must exist in the loaded
  dictionary, or the sync routes fail silently at runtime rather than at build.
