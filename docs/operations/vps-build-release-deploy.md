# Build, release and deployment

## Overview and prerequisites

[`deploy/srx-compose.sh`](../../deploy/srx-compose.sh) is the single Compose,
BuildKit, and release-lifecycle wrapper for SEKMET HIS. Always run stack
operations through it rather than invoking `docker compose` directly: it owns
Compose file selection, environment precedence, optional profiles, detached
source snapshots, release planning, secret materialization, and convergence
readbacks.

For an exhaustive reference of every CLI flag, subcommand, build unit, and
environment variable, see
[Build & deployment flags reference](../BUILD_AND_DEPLOY_FLAGS.md).

Before running a build on the deployment host (for example from `/opt/sekmet-his`):

1. Ensure the repository checkout is clean and at the intended Git revision,
   and keep host-specific settings in gitignored `deploy/site.env` (copied from
   [`deploy/site.env.example`](../../deploy/site.env.example)) plus origin TLS
   files under `deploy/tls/` when `SERVER_SCHEME=https`.
2. Inspect the current active deployment with
   `bash deploy/srx-compose.sh release-status`.
3. Validate the rendered Compose model with `bash deploy/srx-compose.sh config`.
4. Confirm disk headroom with `bash tools/srx-gc.sh preflight` (warns below
   70 GiB, cleans below 60 GiB, stops below 40 GiB).
5. Never delete a live build lock (`/opt/srx-his-state/build.lock`); wait for
   the active owner to finish.

### Environment precedence

`deploy/srx-compose.sh` and its Odoo/service readback runners resolve
configuration in strict precedence order (later layers override earlier
layers):

1. `ozone/ozone-docker-compose/.env` (upstream non-secret defaults; credentials blanked)
2. `deploy/golden.env` (tracked SEKMET non-secret defaults)
3. `deploy/site.env` (optional gitignored host-specific overrides)
4. `/run/srx-his/secrets/application.env` (transient `0600` OpenBao KV v2 materialization; required — sample credentials are never a fallback)
5. Explicit process environment variables passed on the command line

### Detached immutable build snapshots

Every `build` captures the clean primary checkout's commit into a single
persistent detached Git worktree (`<SRX_BUILD_WORKTREES>/.snapshot`),
serialized by `/opt/srx-his-state/source-sync.lock`. The wrapper verifies the
snapshot before build, before activation, and after readiness so later Git
activity in the primary checkout never mutates a running BuildKit graph or
changes an active release.

## First start on an empty host (`build --cold`)

On a brand-new host — or after a full state reset — bootstrap secrets, build
all source images, initialize empty databases, and converge the complete stack
to `ready` in one command:

```bash
sudo bash deploy/srx-compose.sh build --cold
```

What `build --cold` does automatically:

1. **Verifies empty state and TLS:** confirms zero Compose project volumes
   exist (exits `2` if volumes already exist; conversely, plain `build` exits
   `2` on an empty host) and verifies `deploy/tls/sekmet-origin.{crt,key}` when
   `SERVER_SCHEME=https`.
2. **Bootstraps OpenBao (`secrets ensure`):** builds `srx-his/openbao:2.6.1` if
   absent, generates the root-owned `0400` 32-byte static seal key and AppRole
   custody under `/opt/srx-his-secrets-state/`, generates all secrets declared
   in `contracts/deployment-secrets.yaml` (respecting `DEMO=true|false`),
   materializes `/run/srx-his/secrets/application.env` (`0600`), and installs
   `srx-his-openbao.service`. See
   [OpenBao deployment-secret operations](openbao-deployment-secrets.md).
3. **Builds & exports immutable release artifacts:** runs the BuildKit Bake DAG
   and Compose builds, verifies component closure and OMOD/distro provenance,
   and writes the immutable release manifest and runtime distro under
   `/opt/srx-his-state/`.
4. **Converges cold databases and OpenMRS:** holds EIP routes until OpenMRS is
   ready, gives OpenMRS a **4-hour initialization budget** (`SRX_COLD_START=1`,
   monitoring live database growth across the 48,827-item OCL bundle, concept
   CSVs, and 26,420 drugs — roughly 2h10 on typical hardware), and performs the
   expected one-time OpenMRS restart required for first-start OAuth2 servlet
   registration.
5. **Reconciles all owners and proves readiness:** installs and reads back the
   complete Odoo addon set and company/currency setup, initializes Analytics
   (Kafka, Connect, 15 Flink jobs, Superset), reconciles Keycloak realm/clients,
   SEKMET Authority groups/permissions, and both managed profiles
   (`golden-test` and `hospital-admin`), restarts nginx, completes initial
   managed-profile SSO sign-in, opens the outpatient cash desk, starts the held
   EIPs, and runs full runtime/O3 readbacks before recording `ready`.

For long cold builds over SSH, run inside a detached `systemd-run` unit:

```bash
sudo systemd-run --unit=sekmet-build-cold --collect \
  --property=WorkingDirectory=/opt/sekmet-his \
  /usr/bin/bash deploy/srx-compose.sh build --cold
```

`build --cold` converges directly to `ready` — no follow-up `deploy-release`
call is needed.

### Fast development smoke builds (`--skip-content`)

To test build and convergence mechanics without waiting for OCL and the
26,420-drug catalogue:

```bash
sudo bash deploy/srx-compose.sh build --cold --skip-content
sudo bash deploy/srx-compose.sh build --skip-content
```

This skips the `ocl` Initializer domain and Egyptian drug CSVs in OpenMRS and
Odoo, runs OpenMRS Initializer in `continue_on_error` (still failing on any
module startup error), and marks the release `acceptanceEligible: false`. Skipped
files record no checksums, so the next normal `build` loads them cleanly.

## Standard incremental builds and updates

On an already initialized host, form, activate, converge, and prove a new
release with:

```bash
sudo bash deploy/srx-compose.sh build
```

Key behaviors:

- **Dependency-complete reuse:** the planner compares each unit's content
  input digest and daemon image ID against the active manifest, rebuilding
  changed units and affected downstream consumers while reusing unchanged
  images verbatim. Even a scoped `build frontend` includes every other changed
  unit and affected consumer.
- **Selective Compose convergence:** per-service fingerprints derived from the
  rendered Compose model, immutable image IDs, and mounted release inputs keep
  unchanged containers running while recreating changed, stopped, or
  unhealthy services (and all bind-mounted services if a runtime tree is
  replaced).
- **Fenced Odoo upgrades:** when the backed-up Odoo input receipt changes, the
  lifecycle holds `eip-odoo-openmrs`, installs missing addons (`-i` only for
  uninstalled modules so existing `noupdate` settings are preserved), upgrades
  the effective addon set (`-u`), invalidates setting/company/currency/partner
  Initializer checksums so Odoo re-applies them cleanly, and reads back
  installed versions, RPC boundaries, and EGP company setup before starting the
  EIP.
- **Held SENAITE convergence:** holds `eip-openmrs-senaite` through OpenMRS,
  SENAITE Plone language-registry reconciliation, and identity/Authority gates,
  then verifies `SRX_SENAITE_ROUTE_BOUNDARY=PASS` and
  `SRX_SENAITE_CURRENT_STATE=PASS`.
- **Orthanc PACS toggle:** `ENABLE_ORTHANC` defaults to `true`. Setting
  `ENABLE_ORTHANC=false` in `deploy/site.env` omits Orthanc build units,
  services, proxy routes, and PACS gates cleanly.

### Inert candidates, collective test runs, and diagnostics

- **Inert candidate (`--build-only`):** `sudo bash deploy/srx-compose.sh build --build-only`
  forms a candidate under `/opt/srx-his-state/candidates/` without activating
  or touching running containers (incompatible with `--cold`, `--skip-content`,
  and `--deployment-test`).
- **Collective deployment test (`--deployment-test`):**
  `sudo bash deploy/srx-compose.sh build --deployment-test` (or
  `deploy-release --deployment-test <release-id>`) builds all targets
  independently (`--keep-going`), executes every deployment gate whose
  prerequisites passed, marks unsafe descendants `BLOCKED`, and writes an
  atomic TSV ledger (`SRX_DEPLOYMENT_TEST_LEDGER`) under
  `/opt/srx-his-state/history/`. Any failed or blocked gate keeps the release
  failed and exits non-zero.
- **Scoped build check (`build-check`):**
  `sudo bash deploy/srx-compose.sh build-check <unit...>` builds only the
  listed units in `.snapshot`, never writes a candidate or activates, and
  removes temporary tags on exit.
- **Maven qualification (`SRX_MAVEN_TEST_MODE=run`):**
  ```bash
  SRX_MAVEN_TEST_MODE=run sudo bash deploy/srx-compose.sh build-check runtime-artifacts
  ```
  Runs OpenMRS EIP and Flink Testcontainers phases first, then the root Maven
  `-T 4 --fail-at-end` reactor in a disposable pinned toolchain container. Set
  `SRX_MAVEN_TEST_MODULES=:module-a,:module-b` to iterate on specific projects
  before running one unscoped pass.
- **Frontend tests:** release builds default `SRX_FRONTEND_SKIP_TESTS=true`;
  run the standalone frontend test image with:
  ```bash
  sudo bash deploy/srx-compose.sh build-check frontend-tests
  ```
  Inspect its exported `summary.txt` (pass `SRX_FRONTEND_TEST_FILTER=<pkg>` to
  isolate one workspace package).

## Deploying or rolling back an existing release (`deploy-release`)

To activate a `--build-only` candidate, recreate a previously accepted release,
or roll back to a compatible prior release:

```bash
sudo bash deploy/srx-compose.sh deploy-release <release-id>
```

`deploy-release` checks out the release's exact `sourceRevision` into
`.deploy-snapshot` (without moving the primary checkout) and executes the same
fail-closed convergence, reconciliation, proxy restart, and readiness pipeline
as `build`. Direct `activate` is prohibited; `up -d` is a diagnostic primitive
only and never completes a release.

Retained database migrations may prevent rolling back across a schema boundary;
both the scheduler and activation checks reject incompatible rollbacks cleanly.
Never simulate rollback by retagging images or editing `/opt/srx-his-state/live-stack.json`.

## Post-deployment verification

After `build` or `deploy-release` reports `ready`, run the read-only runtime
and access verifiers:

```bash
bash deploy/srx-compose.sh ps
bash deploy/srx-compose.sh release-status
bash tools/verify-d20-runtime.sh
bash tools/verify-o3-enabled-surface.sh
bash tools/verify-sekmet-access-profiles.sh --scope live
```

Then execute the applicable browser verification matrices from
[Project-wide testing strategy](testing-strategy.md). Demo patient seeding
(`tools/seed-egypt-v2.sh --confirm SEED-EGYPT-V2`) is an explicit manual step
and never runs automatically during deployment; see
[Persistent state, seeding and recovery](persistent-state-seeding-and-recovery.md).

## Disk cleanup and BuildKit cache compaction

Use only `tools/srx-gc.sh` (never run broad `docker system prune` or volume
prunes). It protects active, rollback, and complete-candidate releases,
running images, and all persistent data volumes.

```bash
sudo bash tools/srx-gc.sh report
sudo bash tools/srx-gc.sh periodic --dry-run
sudo bash tools/srx-gc.sh cache-compact --dry-run
sudo bash tools/srx-gc.sh cache-compact
```

`cache-compact` prunes only BuildKit records outside the last exact release
build's recorded `cache-graph.json`, preserving shared/in-use records and
cumulative Maven/frontend cache mounts.

## Full destructive state reset

When you deliberately want to wipe all live application volumes and OpenBao
state to perform a clean `build --cold` (while preserving completed release
manifests, source images, and BuildKit caches):

```bash
export SRX_GOLDEN_EVIDENCE_DIR=/opt/srx-his-golden-evidence/<run-id>
sudo -E bash tools/reset-live-golden-state.sh \
  --check \
  --expected-source <exact-git-sha> \
  --expected-release <current-active-release-or-none>

sudo -E bash tools/reset-live-golden-state.sh \
  --confirm DELETE-LIVE-SRX-HIS-APPLICATION-STATE \
  --accept-no-data-rollback \
  --expected-source <exact-git-sha> \
  --expected-release <current-active-release-or-none>
```

The reset takes a before/after inventory of protected build caches and images,
tears down all `ozone-docker-compose` containers/volumes/networks, removes
`srx-his-openbao.service`, `srx-his-secrets`, `/opt/srx-his-secrets-state`, and
`/run/srx-his/secrets/application.env`, and keeps the repository, TLS
certificates, OpenBao image, and BuildKit caches intact. Follow immediately
with `sudo bash deploy/srx-compose.sh build --cold`.
