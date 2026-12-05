# SEKMET HIS — Build, Deployment, and Operational Flags Reference

Every CLI subcommand, flag, default, allowed value, and environment variable below is verified directly against the executable scripts (`deploy/srx-compose.sh`, `deploy/secrets-control.sh`, `tools/openbao-secrets.py`, `tools/srx-gc.sh`, `tools/run-static-ci.py`, `tools/seed-egypt-v2.sh`, `tools/reset-egypt-v2-data.sh`, `tools/reset-live-golden-state.sh`), Compose overlays, `deploy/build/docker-bake.hcl`, and `deploy/stack-contract.json`.

---

## 1. Environment Precedence & Configuration Layers

`deploy/srx-compose.sh` passes `--env-file` arguments to `docker compose` in the following order (later files override earlier files; exported process environment variables override all `--env-file` entries):

| Priority | Source | Purpose |
|---|---|---|
| 1 (lowest) | `ozone/ozone-docker-compose/.env` | Imported upstream Ozone non-secret defaults (credentials blanked) |
| 2 | `deploy/golden.env` | Tracked SEKMET HIS non-secret defaults (hostnames, `TIMEZONE`, `ODOO_ADDONS`, Analytics, PACS) |
| 3 | `deploy/site.env` *(optional, gitignored)* | Host-specific non-secret overrides (copy from [`deploy/site.env.example`](../deploy/site.env.example)) |
| 4 | `/run/srx-his/secrets/application.env` *(or `SRX_LOCAL_ENV_FILE`)* | Transient `0600` OpenBao KV v2 materialization; required (missing file fails closed with exit `78`) |
| 5 (highest) | Process environment (`VAR=val bash deploy/srx-compose.sh ...`) | Explicit per-invocation overrides |

---

## 2. `deploy/srx-compose.sh` — Main Build & Release Orchestrator

### 2.1 Subcommands

| Subcommand | Allowed Flags / Arguments | Scope & Effect | Example |
|---|---|---|---|
| `build` | `[--deployment-test] [--cold] [--skip-content] [--build-only] [unit...]` | Runs cold-start volume precondition, early TLS preflight (when `SERVER_SCHEME=https` and not `--build-only`), `secrets ensure`, GC preflight, clean-worktree check, detached worktree snapshot (`.snapshot`), component-graph check, release planning, parallel BuildKit Bake + Compose build, runtime artifact export, candidate finalization, and (unless `--build-only`) exact-source convergence to `ready`. | `sudo bash deploy/srx-compose.sh build` |
| `build-check` | `<unit> [unit...]` | Scoped diagnostic build in the detached `.snapshot` worktree. Validates `check-compose-shape.py` and builds only the listed units; never writes a candidate, never activates, and deletes temporary image tags on exit. Requires at least one unit (else exit `2`). | `sudo bash deploy/srx-compose.sh build-check frontend` |
| `deploy-release` | `[--deployment-test] <release-id>` | Deploys an existing completed release from `/opt/srx-his-state/releases/<release-id>/manifest.json` using its exact Git `sourceRevision` in `.deploy-snapshot`, then runs the full convergence and readiness pipeline. | `sudo bash deploy/srx-compose.sh deploy-release <release-id>` |
| `release-status` | `[--json]` | Read-only status query against `/opt/srx-his-state`. Observes running container IDs/images and invokes `tools/release-state.py status`. | `bash deploy/srx-compose.sh release-status --json` |
| `scope-status` | *(none)* | Prints JSON describing active scope paths (`scope`, `composeProject`, `stateRoot`, `buildWorktrees`, `buildCacheRoot`, `secretsFile`). | `bash deploy/srx-compose.sh scope-status` |
| `secrets` | `<secrets-subcommand> [args...]` | Delegates directly to `deploy/secrets-control.sh` (see Section 3). | `sudo bash deploy/srx-compose.sh secrets status` |
| `up` | `[docker compose up args...]` | Diagnostic primitive only (never completes a release). Prepares/finalizes Analytics reconciliation around `docker compose up` and checks drift against `live-stack.json`. | `sudo bash deploy/srx-compose.sh up -d` |
| `down` | `[docker compose down args...]` | Passes through to `docker compose down`. **Guarded:** `-v` / `--volumes` is blocked in `live` scope (exit `78`) unless invoked via `tools/reset-live-golden-state.sh`. | `sudo bash deploy/srx-compose.sh down` |
| `config` | `[docker compose config args...]` | Refreshes frontend deps/build contexts and renders the merged Compose model without starting services. | `sudo bash deploy/srx-compose.sh config --services` |
| `ps` / `logs` / `exec` / `run` / `stop` / `restart` | `[docker compose args...]` | Passes directly through to `docker compose --project-name "$COMPOSE_PROJECT_NAME" ...` with resolved env files, compose overlays, and `active-release.env` loaded. | `sudo bash deploy/srx-compose.sh logs -f openmrs` |
| `activate` | `<release-id>` | **Prohibited** for direct operator use; always exits `78` (`use build or deploy-release`). | *(blocked)* |

### 2.2 `build` and `deploy-release` CLI Flags

> **Strict positional order for `build`:** flags are parsed sequentially from `$2` in exact order:
> `deploy/srx-compose.sh build [--deployment-test] [--cold] [--skip-content] [--build-only] [unit...]`
> Placing a flag out of order exits `2`.

| Flag | Default | Allowed Commands & Combinations | Scope / Effect | Example |
|---|---|---|---|---|
| `--deployment-test` | `false` | `build`, `deploy-release`. **Incompatible** with `--build-only` (exit `2`). Must appear first after `build` or `deploy-release`. | Submits every BuildKit/Compose target independently (`--keep-going`), solves Orthanc `build-*` stages independently as `cacheonly` when building Orthanc, runs every deployment gate whose prerequisites passed, marks unsafe descendants `BLOCKED`, and writes an atomic TSV ledger to `$SRX_STATE_ROOT/history/deployment-test-<release>-<stamp>-<pid>.tsv`. Fails nonzero if any gate fails or blocks. | `sudo bash deploy/srx-compose.sh build --deployment-test` |
| `--cold` | `false` | `build` only. **Incompatible** with `--build-only` (exit `2`). Combines with `--deployment-test` (before) and `--skip-content` (after). | First start on an empty application state. Fails (exit `2`) if any Compose project Docker volumes already exist; conversely, a normal `build` without `--cold` fails (exit `2`) if zero volumes exist. Exports `SRX_COLD_START=1` (extending OpenMRS cold-start initialization budget to 4 hours for OCL + 26,420-drug import) and omits held EIPs during initial startup. | `sudo bash deploy/srx-compose.sh build --cold` |
| `--skip-content` | `false` | `build` only (after optional `--deployment-test` and `--cold`). **Incompatible** with `--build-only` (exit `2`). | Fast smoke/development build skipping OCL and the 26,420-drug catalogue (`SRX_INITIALIZER_DOMAINS='!ocl'`, `SRX_INITIALIZER_EXCLUDE_CONCEPTS='concepts-egyptian-drugs*'`, `SRX_INITIALIZER_EXCLUDE_DRUGS='drugs-egyptian*'`, `SRX_INITIALIZER_STARTUP_LOAD=continue_on_error`, `SRX_ODOO_INITIALIZER_EXCLUDE_FILES='product_variant/egyptian_drugs.csv'`, `SRX_RELEASE_ACCEPTANCE_ELIGIBLE=false`). Never acceptance-eligible. | `sudo bash deploy/srx-compose.sh build --cold --skip-content` |
| `--build-only` | `false` | `build` only. **Mutually exclusive** with `--cold`, `--skip-content`, and `--deployment-test` (exit `2`). | Forms an inert candidate under `$SRX_STATE_ROOT/candidates/<release>.env`, marks lifecycle `build_only`, skips TLS preflight and cold-start volume check, and does **not** activate or deploy. | `sudo bash deploy/srx-compose.sh build --build-only` |
| `--json` | `false` | `release-status` only. | Emits structured JSON status from `tools/release-state.py status`. | `bash deploy/srx-compose.sh release-status --json` |

### 2.3 Operator-Configurable Environment Variables for `deploy/srx-compose.sh`

| Variable | Default | Allowed Values | Scope / Effect | Example |
|---|---|---|---|---|
| `SRX_DEPLOYMENT_SCOPE` | `live` | `live` *(any other value exits `2`)* | Selects the canonical live deployment scope (`/opt/srx-his-state`, `/opt/srx-his-build-worktrees`, `ozone-docker-compose`). | `SRX_DEPLOYMENT_SCOPE=live` |
| `COMPOSE_PROJECT_NAME` | `ozone-docker-compose` | Valid Compose project name | Compose project namespace and volume/container label filter. | `COMPOSE_PROJECT_NAME=ozone-docker-compose` |
| `SRX_STATE_ROOT` | `/opt/srx-his-state` | Absolute directory path | Stores `active-release.env`, `live-stack.json`, `releases/`, `candidates/`, `runtime-distros/`, `history/`, `cache/`, `build.lock`, `reconciliation/`. | `SRX_STATE_ROOT=/opt/srx-his-state` |
| `SRX_BUILD_WORKTREES` | `/opt/srx-his-build-worktrees` | Absolute directory path | Holds persistent detached Git worktrees `.snapshot` and `.deploy-snapshot`. | `SRX_BUILD_WORKTREES=/opt/srx-his-build-worktrees` |
| `SRX_BUILD_CACHE_ROOT` | `${SRX_STATE_ROOT}/cache` | Absolute directory path | Content-addressed Maven/frontend contexts, `maven-test-repository`, and BuildKit release pointer. | `SRX_BUILD_CACHE_ROOT=/opt/srx-his-state/cache` |
| `SRX_SECRETS_STATE_ROOT` | `/opt/srx-his-secrets-state` | Absolute directory path | OpenBao static seal key, AppRole custody, recovery key, and `lifecycle.lock`. | `SRX_SECRETS_STATE_ROOT=/opt/srx-his-secrets-state` |
| `SRX_LOCAL_ENV_FILE` | `/run/srx-his/secrets/application.env` | File path | Overrides path to OpenBao-materialized secrets env file. | `SRX_LOCAL_ENV_FILE=/run/srx-his/secrets/application.env` |
| `SRX_PRIMARY_ROOT` | `$REPO_ROOT` | Absolute path (else exit `2`) | Sets `SRX_HOST_CONFIG_ROOT` for host-provisioned files (`deploy/site.env`, `deploy/tls/`). Propagated automatically to detached snapshots. | `SRX_PRIMARY_ROOT=/opt/sekmet-his` |
| `SRX_SOURCE_SYNC_LOCK` | `/opt/srx-his-state/source-sync.lock` | File path | Serializes primary worktree clean-check and detached snapshot creation. | `SRX_SOURCE_SYNC_LOCK=/opt/srx-his-state/source-sync.lock` |
| `ENABLE_SSO` | `true` | `true`, `false` | Keeps `*-sso.yml` overlays and `docker-compose-keycloak.yml` when `true`; drops them when `false` (recovery/debug only). Adds `auth_oidc,auth_oauth_autologin,sso_user_roles` to Odoo reconciliation. | `ENABLE_SSO=false bash deploy/srx-compose.sh config` |
| `ENABLE_ORTHANC` | `true` *(resolved: env → `site.env` → `golden.env` → `.env`)* | `true`, `false` *(else exit `2`)* | Enables Orthanc PACS, `orthanc-auth-service`, `eip-openmrs-orthanc`, `--profile orthanc`, `docker-compose-orthanc-proxy.yml`, Maven `orthanc` profile, and Orthanc SPA configs. Setting `false` in `deploy/site.env` disables PACS cleanly on smaller hosts. | `ENABLE_ORTHANC=false` |
| `DEMO` | `true` *(resolved: env → `site.env` → `golden.env`)* | `true`, `false` | When `true`, enables fast-test login autofill (`sekmet-50` / `sekmettest`) and demo profile passwords. Set `DEMO=false` in `deploy/site.env` for production hospital deployments (disables autofill and generates 40-char random passwords on fresh bootstrap, preserved across rebuilds). | `DEMO=false` |
| `DISTRO_PATH` | Active release's `DISTRO_PATH`, else `$REPO_ROOT/deploy/distro` | Directory path | Writable release-scoped runtime distro tree used by Ozone's `exportPaths()`. | `DISTRO_PATH=/opt/srx-his-state/runtime-distros/<id>` |
| `SRX_RECONCILE_FORCE` | `0` | `0`, `1` *(else exit `2`)* | Forces re-execution of Analytics one-shots and `tools/reconcile-d20-state.sh`, ignoring cached receipts. | `SRX_RECONCILE_FORCE=1 sudo bash deploy/srx-compose.sh up -d` |
| `SRX_FRONTEND_SKIP_TESTS` | `true` | `true`, `false` *(else exit `2`)* | Passed as build arg to `frontend`. `true` skips comprehensive suites inside the release frontend image; use `build-check frontend-tests` for full test runs. | `SRX_FRONTEND_SKIP_TESTS=false sudo bash deploy/srx-compose.sh build-check frontend` |
| `SRX_FRONTEND_TEST_FILTER` | `""` *(empty)* | Empty or single workspace package name | Passed to `frontend` and `frontend-tests` build args. Empty runs full 5-worker graph; package name runs isolated single-worker diagnostic. | `SRX_FRONTEND_TEST_FILTER=@openmrs/esm-patient-chart-app sudo bash deploy/srx-compose.sh build-check frontend-tests` |
| `SRX_FRONTEND_TASK_CACHE_PROBE` | `stable` | Arbitrary string | Build arg on `frontend`; change from `stable` to invalidate only the post-overlay step and audit Turbo's cache. | `SRX_FRONTEND_TASK_CACHE_PROBE=probe-1 sudo bash deploy/srx-compose.sh build-check frontend` |
| `SRX_MAVEN_TEST_MODE` | `package` | `package`, `run` | `package` compiles tests (`-DskipTests`) inside BuildKit `runtime-artifacts`. `run` is valid **only** with `build-check runtime-artifacts` (requires `ENABLE_ORTHANC=true`), running Docker-backed Maven tests in a disposable `maven-test-toolchain` container. | `SRX_MAVEN_TEST_MODE=run sudo bash deploy/srx-compose.sh build-check runtime-artifacts` |
| `SRX_MAVEN_TEST_MODULES` | `""` *(empty)* | Comma-separated Maven `-pl` project list (`[A-Za-z0-9_.:,-]*`) | Used with `SRX_MAVEN_TEST_MODE=run build-check runtime-artifacts` to test only selected Maven modules. | `SRX_MAVEN_TEST_MODE=run SRX_MAVEN_TEST_MODULES=:openmrs-eip sudo bash deploy/srx-compose.sh build-check runtime-artifacts` |
| `SRX_MAVEN_THREADS` | `4` | `4` *(enforced fail-closed in `maven-artifacts.Dockerfile`)* | Fixed Maven `-T 4` reactor parallelism across all modes. | `SRX_MAVEN_THREADS=4` |
| `SRX_BUILDX_BUILDER` | `srx-his` | Docker Buildx builder name | Dedicated `docker-container` BuildKit builder used by `tools/ensure-buildkit-builder.sh` and `tools/srx-gc.sh`. | `SRX_BUILDX_BUILDER=srx-his` |

---

## 3. Secrets Control (`deploy/secrets-control.sh` & `tools/openbao-secrets.py`)

Always invoke via `sudo bash deploy/srx-compose.sh secrets <subcommand>`. Manages the dedicated `srx-his-secrets` Compose project (`srx-his/openbao:2.6.1`, bound strictly to `127.0.0.1:8200`).

### 3.1 `secrets` Subcommands

| Subcommand | Arguments | Lock Taken | Scope / Effect | Example |
|---|---|---|---|---|
| `status` | *(none)* | None | Prints OpenBao JSON status (`initialized`, `sealed`, `seal_type`, `migration`, `standby`, `version`). | `sudo bash deploy/srx-compose.sh secrets status` |
| `build-check` | *(none)* | `build.lock` | Source-builds `srx-his/openbao:2.6.1` via the `srx-his` BuildKit builder (`--pull=false`) and verifies image presence. | `sudo bash deploy/srx-compose.sh secrets build-check` |
| `init` | *(none)* | `lifecycle.lock` (exclusive) | Idempotent fresh-host bootstrap: generates 32-byte `openbao-static-seal.key` (`0400`), starts OpenBao, runs `bootstrap-fresh` (respecting `DEMO`), revokes root token, writes `openbao-recovery.key` (`0400`), and materializes `/run/srx-his/secrets/application.env`. | `sudo bash deploy/srx-compose.sh secrets init` |
| `ensure` | *(none)* | `lifecycle.lock` (exclusive) | Invoked automatically before every `build` and `deploy-release`. Bootstraps a fresh OpenBao if absent (or starts/extends an existing one with `extend-generated`, respecting `DEMO=false`), optionally restores an offline `deploy/secrets/setup-state/manifest.json` bundle if present, and installs/enables `srx-his-openbao.service`. | `sudo bash deploy/srx-compose.sh secrets ensure` |
| `boot` | *(none)* | `lifecycle.lock` (exclusive) | Invoked by `srx-his-openbao.service` at host boot. Validates root `0400` custody files, starts OpenBao, waits for static auto-unseal, and materializes `application.env`. | `sudo bash deploy/srx-compose.sh secrets boot` |
| `materialize` | `[--output <path>]` | None | Authenticates via AppRole and atomically writes KV v2 secrets to mode `0600` env file. | `sudo bash deploy/srx-compose.sh secrets materialize` |
| `extend-generated` | `[--output <path>] [--demo true\|false]` | `lifecycle.lock` (exclusive) | Adds any newly declared `generated` keys from `contracts/deployment-secrets.yaml`, removes retired keys, preserves existing values byte-for-byte (skipping demo-login convergence when `DEMO=false`), and re-materializes. | `sudo bash deploy/srx-compose.sh secrets extend-generated` |
| `capture-setup-state` | `--output <absolute-dir>` | `lifecycle.lock` (exclusive) | Cold-archives `openbao-data` & `openbao-audit` volumes + custody files + `manifest.json` into a new absolute directory **outside** the repository checkout for encrypted offline backup. | `sudo bash deploy/srx-compose.sh secrets capture-setup-state --output /root/openbao-backup` |
| `verify-setup-state` | `[--manifest <path>] [--output <path>] [--timeout 60]` | `lifecycle.lock` (exclusive) | Verifies running OpenBao against an offline capture `manifest.json` and re-materializes on exact match. | `sudo bash deploy/srx-compose.sh secrets verify-setup-state --manifest /root/openbao-backup/manifest.json` |

### 3.2 `tools/openbao-secrets.py` Environment Variables

| Variable | Default | Scope / Effect |
|---|---|---|
| `BAO_ADDR` | `http://127.0.0.1:8200` | OpenBao HTTP API address (`--address`). |
| `SRX_SECRETS_STATE_ROOT` | `/opt/srx-his-secrets-state` | Custody directory for static seal key, AppRole files, recovery key, and `lifecycle.lock`. |
| `SRX_OPENBAO_ROLE_ID_FILE` | `/opt/srx-his-secrets-state/openbao-role-id` | AppRole `role_id` file (`--role-id-file`). |
| `SRX_OPENBAO_SECRET_ID_FILE` | `/opt/srx-his-secrets-state/openbao-approle-secret-id` | AppRole `secret_id` file, mode `0400` (`--secret-id-file`). |
| `DEMO` | `true` *(from env / `site.env` / `golden.env`)* | `false` randomizes managed profile passwords (40 chars) and disables demo password convergence. |
| `SRX_SOURCE_REVISION` | `git rev-parse HEAD` | 40-char SHA recorded on the source-built OpenBao image and capture manifest. |

---

## 4. Host & Stack Configuration (`deploy/golden.env` & `deploy/site.env`)

Place host-specific overrides in gitignored `deploy/site.env` (copied from [`deploy/site.env.example`](../deploy/site.env.example)) so tracked `deploy/golden.env` stays clean for detached build worktrees.

### 4.1 Core, Hostname, TLS & Proxy Variables

| Variable | `golden.env` Default | Compose Fallback | Allowed Values | Scope / Effect |
|---|---|---|---|---|
| `DEMO` | `true` | — | `true`, `false` | Fast-test login autofill & demo passwords (`true`) vs. production hardening (`false`). |
| `ENABLE_SSO` | `true` | `false` (`.env`) | `true`, `false` | Enables Keycloak, `sekmet-authority`, `*-sso.yml` overlays, and 3 Odoo SSO addons. |
| `ENABLE_ORTHANC` | `true` | — | `true`, `false` | Enables Orthanc 1.13 PACS + 11 plugins + `eip-openmrs-orthanc`. |
| `TIMEZONE` | `Africa/Cairo` | `UTC` | IANA TZ name | Hospital wall-clock timezone across services and `backup` (`TZ`). |
| `NUMBER_OF_DEMO_PATIENTS` | `25` | — | Positive integer (`seed-egypt-v2.sh` requires `25`) | Forwarded to `demo-data` as `OPENMRS_DEMO_PATIENTS`. |
| `SRX_ETA_TRANSPORT_ENABLED` | `false` | — | `true`, `false` | Controls live Egyptian Tax Authority (ETA) e-Receipt transport in `srx_l10n_eg_ereceipt` (off by default). |
| `SERVER_SCHEME` | `https` | `http` | `https`, `http` | Public URL scheme. When `https`, `build` requires `deploy/tls/sekmet-origin.crt` and `.key` (exit `78` if absent). |
| `SEKMET_COOKIE_DOMAIN` | `.example.org` | `.example.org` (`proxy`), `""` (`sekmet-authority`) | Leading-dot parent domain | Shared cross-app cookie domain (e.g., `.hospital.example.org`). |
| `HOST_NAME` | `sekmet-clinical.example.org` | `localhost` | FQDN | Base clinical hostname. |
| `SEKMET_PORTAL_HOSTNAME` | `sekmet.example.org` | — | FQDN | Public hostname for SEKMET Authority & app launcher. |
| `O3_HOSTNAME` | `sekmet-clinical.example.org` | `${HOST_NAME}` | FQDN | Public hostname for OpenMRS O3 SPA & `/openmrs` backend. |
| `KEYCLOAK_HOSTNAME` | `sekmet-auth.example.org` | `${HOST_NAME}:8084` | FQDN | Public hostname for Keycloak 26 OIDC. |
| `ODOO_HOSTNAME` | `sekmet-erp.example.org` | `${HOST_NAME}:8069` | FQDN | Public hostname for Odoo 17 ERP. |
| `SENAITE_HOSTNAME` | `sekmet-lims.example.org` | `${HOST_NAME}:8081` | FQDN | Public hostname for SENAITE LIMS. |
| `SUPERSET_HOSTNAME` | `sekmet-analytics.example.org` | `${HOST_NAME}:8088` | FQDN | Public hostname for Apache Superset 4. |
| `ORTHANC_HOSTNAME` | `sekmet-pacs.example.org` | `${HOST_NAME}:8889` | FQDN | Canonical PACS hostname. |
| `ORTHANC_ACCEPTED_HOSTNAME` | `sekmet-his-pacs.example.org` | — | FQDN | Optional secondary PACS hostname routed to the same Orthanc instance. |
| `PROXY_CLIENT_MAX_BODY_SIZE` | *(unset)* | `20m` | Nginx size (`20m`, `50m`) | Nginx `client_max_body_size` on `proxy`. |
| `FRAME_ANCESTORS` | *(unset)* | `""` | Space-separated origins | Optional CSP `frame-ancestors` override on `proxy`. |

### 4.2 Imaging (Orthanc PACS), Analytics (Flink / Kafka / Superset) & Odoo Addons

| Variable | `golden.env` Default | Compose Fallback | Scope / Effect |
|---|---|---|---|
| `ORTHANC_MAXIMUM_STORAGE_SIZE_MB` | `65536` (64 GiB) | *(required with Orthanc)* | Fail-closed Orthanc storage quota (`MaximumStorageMode=Reject`), verified by `check-compose-shape.py`. |
| `EIP_IMAGING_MODALITY` | `CT` | `""` | Default DICOM modality on native O3 imaging worklist entries (`CT`, `MR`, `CR`, `US`, etc.). |
| `EIP_IMAGING_STATION_AET` | *(unset)* | `""` | Optional scheduled station AE Title for modality devices. |
| `EIP_IMAGING_POLL_INITIAL_DELAY_MILLIS` / `EIP_IMAGING_POLL_INTERVAL_MILLIS` | *(unset)* | `10000` / `10000` | Initial delay and polling interval (ms) for Orthanc `/changes` feed in `eip-openmrs-orthanc`. |
| `SUPERSET_CLIENT_ENABLED` | `true` | `false` | Enables Keycloak `sekmet-analytics` OIDC client provisioning. |
| `SUPERSET_DB` / `SUPERSET_DB_USER` / `SUPERSET_ADMIN_USERNAME` / `SUPERSET_LOAD_EXAMPLES` | `superset` / `superset` / `admin` / `no` | — | Apache Superset 4 database and initialization settings. |
| `ANALYTICS_DB_NAME` / `ANALYTICS_DB_USER` / `ANALYTICS_DATASOURCE_NAME` | `analytics` / `analytics` / `Analytics` | — | Flattened PostgreSQL analytics warehouse and Superset datasource settings. |
| `ANALYTICS_CREATE_TOPICS` | 56 topics (`50 emr.openmrs.*` + `6 erp.public.*`) | — | Exact Kafka topic inventory ensured by `kafka-setup`. |
| `ANALYTICS_TOTAL_PROCESS_MEMORY` / `ANALYTICS_TASK_MANAGER_SLOTS` / `ANALYTICS_TASK_PARALLELISM` / `ANALYTICS_EXPECTED_JOB_COUNT` | `4g` / `20` / `1` / `15` | `4g` / `20` / `1` / `15` | Apache Flink TaskManager sizing and healthcheck job-count gate. |
| `ANALYTICS_NETWORK_MEMORY_MIN` / `_MAX`, `ANALYTICS_MANAGED_MEMORY_FRACTION` / `_SIZE`, `ANALYTICS_TASK_HEAP_MEMORY` / `_OFF_HEAP_MEMORY`, `ANALYTICS_FRAMEWORK_HEAP_MEMORY` / `_OFF_HEAP_MEMORY` | *(unset)* | `500m`/`500m`, `0.5`/`1g`, `1g`/`256m`, `256m`/`128m` | Fine-grained Flink JVM memory tuning in `docker-compose-analytics.yml`. |
| `ODOO_ADDONS` | 134 unconditional modules (+3 SSO modules automatically when `ENABLE_SSO=true` → 137 total) | 8 base modules | Reconciled and read back (`state == 'installed'`) on every release activation. |

---

## 5. `tools/srx-gc.sh` — Bounded Build & Release Garbage Collection

Garbage collection never removes containers, persistent volumes, databases, active/rollback/complete-candidate releases, or active `exec.cachemount` / `inUse` / `shared` BuildKit records.

### 5.1 Subcommands & CLI Flags

| Subcommand / Flag | Default | Scope / Effect | Example |
|---|---|---|---|
| `report` *(default)* | Default mode | Read-only disk usage report (root FS, thresholds, BuildKit builder, releases, runtime-distros, cache, tmp). | `sudo bash tools/srx-gc.sh report` |
| `preflight` | — | Runs automatically before builds. Warns `< 70 GiB`, runs full bounded cleanup `< 60 GiB`, fails closed (exit `88`) `< 40 GiB`. | `sudo bash tools/srx-gc.sh preflight --wait` |
| `periodic` | — | Bounded cleanup; if free space remains `< 70 GiB` (and not `--dry-run`), also compacts BuildKit cache against the active `cache-graph.json`. | `sudo bash tools/srx-gc.sh periodic --wait` |
| `post-build` | — | Runs automatically after builds (`--lock-held`) for bounded cleanup without extra cache compaction. | `sudo bash tools/srx-gc.sh post-build --lock-held` |
| `cache-compact` | — | Retries exact-graph BuildKit cache compaction against the recorded `cache-graph.json`, preserving 100% of kept graph & cache mounts. | `sudo bash tools/srx-gc.sh cache-compact --wait` |
| `--wait` / `--lock-held` / `--dry-run` / `--release <id>` | All `false` / `""` | Block on `build.lock`; assert caller holds lock; log actions without deleting; target a specific release's `cache-graph.json`. | `sudo bash tools/srx-gc.sh periodic --dry-run` |

### 5.2 Threshold & Retention Environment Variables

| Variable | Default | Scope / Effect |
|---|---|---|
| `SRX_GC_WARN_GIB` | `70` | Warning threshold & `periodic` cache-compaction trigger (GiB). |
| `SRX_GC_CLEAN_GIB` | `60` | `preflight` full bounded-cleanup trigger (GiB). |
| `SRX_GC_STOP_GIB` | `40` | Hard fail-closed floor (exit `88`) below which builds refuse to start (GiB). |
| `SRX_GC_KEEP_ROLLBACKS` | `1` | Number of historical `active-*.env` rollback releases protected in addition to active & candidate releases. |
| `SRX_GC_DU_TIMEOUT_SECONDS` | `30` | Per-path `timeout` for `du` and `docker volume inspect` in `report`. |

---

## 6. Seeding, Reset & Static CI Tools

| Script | Key Flags & Env Vars | Effect | Example |
|---|---|---|---|
| `tools/run-static-ci.py` | `--only [CHECK_ID ...]` | Runs all **51** static verification gates declared in `testing/test-catalog.yaml` (no Docker required), or only listed check IDs. | `python3 tools/run-static-ci.py` |
| `tools/seed-egypt-v2.sh` | `--confirm SEED-EGYPT-V2` *(required)* | Manual-only seeding of the 25 Egyptian V2 demo patients (`manual-seed` Compose profile) + `verify-egypt-v2-runtime.sh --wait`. Idempotent when 25 patients already exist. | `sudo bash tools/seed-egypt-v2.sh --confirm SEED-EGYPT-V2` |
| `tools/reset-egypt-v2-data.sh` | `--check` OR `--confirm RESET-EGYPT-V2-DATA` | Takes verified `SHA256SUMS` backups under `$SRX_STATE_ROOT/manual-backups/`, then purges patient-domain data across OpenMRS, Odoo, SENAITE, Analytics, and EIP. Never triggers seeding. | `sudo bash tools/reset-egypt-v2-data.sh --check` |
| `tools/reset-live-golden-state.sh` | `--check` OR (`--confirm DELETE-LIVE-SRX-HIS-APPLICATION-STATE` + `--accept-no-data-rollback` + `SRX_GOLDEN_EVIDENCE_DIR=/opt/srx-his-golden-evidence/<run>`), plus `--expected-source <40hex>` and `--expected-release <id\|none>` | Full teardown of application containers/volumes/networks and OpenBao state to prepare for `build --cold`, strictly preserving completed releases and BuildKit caches (fail-closed before/after inventory proof). | `sudo bash tools/reset-live-golden-state.sh --check --expected-source <sha> --expected-release <id\|none>` |

---

## 7. Build Targets & Image Inventory (`docker-bake.hcl`, `local-source-images.txt`)

Every target below is valid as `<unit>` in `deploy/srx-compose.sh build [unit...]` or `deploy/srx-compose.sh build-check <unit...>`:

| Build Unit (`srx-his/<name>:${SRX_RELEASE_TAG}`) | Executor | Feature Gate / Dependencies | Notes |
|---|---|---|---|
| `runtime-artifacts` | Bake | `ENABLE_ORTHANC` | Full Maven `-T 4` reactor (`maven-artifacts.Dockerfile`). Supports `SRX_MAVEN_TEST_MODE=run` under `build-check runtime-artifacts`. |
| `keycloak` | Compose | — | Quarkus-augmented Keycloak 26 + delegated-audit SPI. |
| `sekmet-authority` | Compose | — | Stateless bilingual SEKMET Authority portal. |
| `eip-client` | Bake | `runtime-artifacts` | Shared image for all EIP Camel routes (CLI aliases `eip-odoo-openmrs`, `eip-openmrs-senaite`, `eip-openmrs-orthanc` resolve to `eip-client`). |
| `openmrs` | Bake | `runtime-artifacts` | OpenMRS Core 2.8.8 + 35 OMODs (scoped `build openmrs` uses `openmrs-runtime`). |
| `frontend` | Compose | `SRX_FRONTEND_SKIP_TESTS` | O3 SPA assembly (`Yarn 4.10.3` + `Turbo 2.9.14`, 5-way parallel). |
| `odoo` | Compose | — | Odoo 17 Community + 7 OCA repos + `srx_hospital_finance` / `srx_hospital_claims` / `srx_l10n_eg_ereceipt`. |
| `fhir-odoo` | Bake | `runtime-artifacts` | Rate-limited FHIR R4 financial read-facade bridge. |
| `senaite-base` / `senaite` | Bake | `senaite` depends on `senaite-base` | SENAITE LIMS + Plone + `ftw.oidcauth` + `senaite.monkeypatches`. |
| `orthanc` / `orthanc-auth-service` | Bake | **Requires `ENABLE_ORTHANC=true`** (else exit `2`) | Unified Debian 13 Orthanc 1.13 + 11 plugins + OHIF 3.13.10 / VolView 4.5.1 / Stone WASM / Online3DViewer 0.18.0 + Keycloak auth service. |
| `demo-data` | Bake | `runtime-artifacts` | Egyptian V2 demo generator (`manual-seed` profile). |
| `env-substitution` / `backup` | Compose | — | Config template renderer & `restic-compose-backup` scheduler. |
| `analytics` / `analytics-connect` / `analytics-connect-setup` / `superset` | Bake | `analytics` & `analytics-connect` depend on `runtime-artifacts` (`analytics-connect-setup` does not) | Apache Flink streaming ETL (scoped `build analytics` uses `analytics-runtime`), Debezium Kafka Connect, and Apache Superset 4.0.1 SSO/RTL. |
| `frontend-tests` *(diagnostic-only)* | Bake | `build-check frontend-tests` only | Runs full frontend test suite outside release image assembly; honors `SRX_FRONTEND_TEST_FILTER`. |
