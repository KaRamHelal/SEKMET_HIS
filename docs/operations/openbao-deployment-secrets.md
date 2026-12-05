# OpenBao deployment-secret operations

## Authority and scope

OpenBao KV v2 is the sole deployment-secret authority. The executable
inventory is [`contracts/deployment-secrets.yaml`](../../contracts/deployment-secrets.yaml),
not an environment sample, Compose file, or this runbook. It declares
38 generated values and 5 optional external-provider values (43 keys in total).
Five generated client UUIDs are stable identifiers and are not rotated with
passwords.

The supported lifecycle has one owner and one gateway:

| Responsibility | Canonical owner |
|---|---|
| Key inventory and classification | `contracts/deployment-secrets.yaml` |
| Value generation, validation, and KV operations | `tools/openbao-secrets.py` |
| Operator command gateway | `bash deploy/srx-compose.sh secrets ...` |
| Application environment gateway | `deploy/srx-compose.sh` |
| Transient application input | `/run/srx-his/secrets/application.env` |
| Static authority audit | `python3 tools/check-deployment-secrets.py` |

No application, seed program, migration, database helper, or env-substitution
process may independently generate a deployment credential. Demo and Egyptian
V2 seeding are separate manual operations and never run from the secret
lifecycle.

## Fresh-host bootstrap and setup state

Every fresh host starts without pre-baked secrets in Git. On first run, `bash
deploy/srx-compose.sh secrets ensure` (invoked automatically by `build` and
`deploy-release`) builds the source-pinned OpenBao image if absent, generates a
fresh 32-byte static seal key under `/opt/srx-his-secrets-state/openbao-static-seal.key`
(root-owned `0400`), initializes OpenBao with static auto-unseal, creates the
KV v2 mount and scoped AppRole (`srx-his-deployer`), generates every secret
declared in `contracts/deployment-secrets.yaml`, revokes the one-time initial
root token, writes the recovery key (`0400`), and materializes
`/run/srx-his/secrets/application.env` (mode `0600`).

When `DEMO=true` (the quick-evaluation default), the two managed logins
(`sekmet-50` and `sekmettest`) keep their fast-test initial passwords so
evaluators can sign in immediately after deployment. For production hospital
deployments, set `DEMO=false` in `deploy/site.env` before bootstrapping so
OpenBao generates and preserves 40-character random passwords for both
accounts and disables login autofill.

If an organization optionally maintains a private offline setup-state capture
bundle outside Git (and stages it into gitignored `deploy/secrets/setup-state/`
only during an offline host restore — never leaving files there during static CI
or committing them), `secrets ensure` detects `manifest.json` and
restores/verifies that exact capture instead of bootstrapping fresh values.

## Build order: `secrets ensure` first

Every `build` and `deploy-release` runs `bash deploy/srx-compose.sh secrets
ensure` before it loads the environment (every wrapper command reads the
materialization and fails closed without it):

| OpenBao on the host | `ensure` does |
|---|---|
| Absent (fresh host or after reset, no local `setup-state/manifest.json`) | generate a fresh 32-byte static seal key, build OpenBao if absent, start and initialize OpenBao, generate all contract secrets and AppRole custody, revoke the initial root token, materialize `application.env`, install and start `srx-his-openbao.service`; prints `OPENBAO_SETUP_STATE=BOOTSTRAPPED` |
| Present (existing host, no local `setup-state/manifest.json`) | start OpenBao if stopped, wait for static auto-unseal, run `extend-generated` to add any new contract keys and materialize `application.env`; prints `OPENBAO_SETUP_STATE=VERIFIED` |
| Optional private `setup-state/manifest.json` present | verify files against the manifest, restore or verify custody and volumes, verify document version and SHA-256, materialize `application.env`; prints `OPENBAO_SETUP_STATE=RESTORED` or `VERIFIED` |

A new host needs only the repository checkout, Docker, TLS certificates for its
configured domain, and `deploy/site.env`; `bash deploy/srx-compose.sh build --cold`
bootstraps OpenBao and builds the full stack.

## Control-plane topology and state

OpenBao v2.6.1 is built from the repository's exact source pin. It runs as the
separate `srx-his-secrets` Compose project and publishes only
`127.0.0.1:8200`:

| State | Location | Source |
|---|---|---|
| Raft data | `srx-his-secrets_openbao-data` volume | initialized locally by `secrets ensure` (or restored from offline capture) |
| Audit data | `srx-his-secrets_openbao-audit` volume | initialized locally by `secrets ensure` (or restored from offline capture) |
| AppRole role ID | `/opt/srx-his-secrets-state/openbao-role-id`, `0644` | generated locally during fresh bootstrap |
| Static seal key | `/opt/srx-his-secrets-state/openbao-static-seal.key`, root `0400`, 32 bytes | generated from `/dev/urandom` during fresh bootstrap |
| AppRole secret ID | `/opt/srx-his-secrets-state/openbao-approle-secret-id`, root `0400` | generated locally during fresh bootstrap |
| Recovery key | `/opt/srx-his-secrets-state/openbao-recovery.key`, root `0400` | written once during fresh bootstrap |
| Boot owner | `/etc/systemd/system/srx-his-openbao.service` | `deploy/systemd/srx-his-openbao.service` |
| Lifecycle lock | `/opt/srx-his-secrets-state/lifecycle.lock` | excludes concurrent reset, deploy, and capture |
| Materialization | `/run/srx-his/secrets/application.env` | transient, atomic, mode `0600` |

A full state reset removes the `srx-his-secrets` project, both volumes, the
custody files, the boot unit, and the materialization after the application
teardown, and proves they are gone; the next `build --cold` bootstraps fresh
local custody (or restores an optional offline capture). The OpenBao image is
preserved like every other build output; `ensure` rebuilds it when absent.

## Boot and environment precedence

`srx-his-openbao.service` runs `bash deploy/srx-compose.sh secrets boot` on
every host start: it validates both custody files, starts OpenBao, waits for
static auto-unseal, and materializes `/run/srx-his/secrets/application.env`
(running `verify-setup-state` when an optional offline `setup-state/manifest.json`
is present, or `wait-unsealed` + `materialize` on standard fresh-bootstrapped
hosts). The container copies the seal key into private tmpfs before dropping
privileges. Invalid or absent custody, or manifest drift, fails boot closed.

`deploy/srx-compose.sh` loads configuration in strict precedence order (later
layers override earlier layers; see
[Build & deployment flags reference](../BUILD_AND_DEPLOY_FLAGS.md)):

1. `ozone/ozone-docker-compose/.env` (imported upstream public defaults; credentials blanked)
2. `deploy/golden.env` (tracked SEKMET non-secret defaults)
3. `deploy/site.env` (optional gitignored host overrides)
4. `/run/srx-his/secrets/application.env` (transient `0600` OpenBao materialization — sole credential source; sample credentials are never a fallback)
5. Explicit process environment variables passed on the command line

Never print or copy the materialization. Check only metadata:

```bash
stat -c 'mode=%a bytes=%s owner=%U:%G' \
  /run/srx-his/secrets/application.env
```

## Extending contract keys and offline captures

To add newly declared contract keys or capture an offline backup of OpenBao:

```bash
bash deploy/srx-compose.sh secrets extend-generated
bash deploy/srx-compose.sh secrets capture-setup-state \
  --output /opt/srx-his-secrets-state/captures/<UTC-stamp>
bash deploy/srx-compose.sh secrets verify-setup-state \
  --manifest /opt/srx-his-secrets-state/captures/<UTC-stamp>/manifest.json
```

`extend-generated` adds only contract keys absent from the document,
preserves every existing value byte for byte, removes recognized retired keys,
converges the two managed development logins only when `DEMO=true` (leaving
randomized production passwords untouched when `DEMO=false`), and writes with
compare-and-set. `capture-setup-state` stops OpenBao briefly for cold copies of
both volumes and custody files, restarts it (also on any failure), proves the
document unchanged, and writes `manifest.json`. Store any captured setup-state
bundle strictly offline outside the repository checkout; never commit files
under `deploy/secrets/setup-state/` (`tools/check-deployment-secrets.py` fails
closed if any private custody or archive file is present there).

## Custody and offline backups

Host root owns the static seal key (`/opt/srx-his-secrets-state/openbao-static-seal.key`),
AppRole secret ID (`/opt/srx-his-secrets-state/openbao-approle-secret-id`), and
recovery key (`/opt/srx-his-secrets-state/openbao-recovery.key`); none of them
enter the application environment. Store offline backups of the static seal
key, recovery key, and OpenBao volume snapshots in an encrypted, restricted
location (directories `0700`, files `0600`) separate from the deployment host.
Never copy `/run/srx-his/secrets/application.env` into Git, documentation,
shell history, or screenshots.

## Retired commands

`import-legacy`, `enable-auto-boot`, and `rotate` are retired migration
commands refused by `deploy/secrets-control.sh`. Use
`bash deploy/srx-compose.sh secrets ensure` (or `secrets init` for an explicit
fresh bootstrap) and `bash deploy/srx-compose.sh secrets extend-generated` for
normal lifecycle operations.

## Managed identity passwords (`DEMO=true` vs `DEMO=false`)

OpenBao owns the canonical password keys for both managed identities:
`SEKMET_TEST_PASSWORD` for `golden-test` (`sekmettest`) and
`SEKMET_HOSPITAL_ADMIN_PASSWORD` for `hospital-admin` (`sekmet-50`).

- **`DEMO=true` (evaluation mode):** fresh bootstrap and `extend-generated` set
  `SEKMET_TEST_PASSWORD=sekmettest` and `SEKMET_HOSPITAL_ADMIN_PASSWORD=sekmet-50`
  so evaluators can sign in immediately.
- **`DEMO=false` (production hardening in `deploy/site.env`):** fresh bootstrap
  generates 40-character random passwords for both accounts, and subsequent
  `extend-generated` and rebuild runs preserve those randomized passwords
  without overwriting them.

The complete `build` or `deploy-release` lifecycle consumes the materialization
and reconciles both profiles in order.

## Odoo credential path

Odoo consumes credentials from the same OpenBao authority and has no standalone
post-deployment password setter:

| OpenBao key | Consumer boundary |
|---|---|
| `ODOO_DB_PASSWORD` | PostgreSQL Odoo role, Odoo database connection, and Analytics Flink jobs |
| `ODOO_MASTER_PASSWORD` | `env-substitution` to Odoo `admin_passwd` (`odoo.conf`) |
| `ODOO_PASSWORD` | Odoo `base.user_admin` (applied via ORM by `odoo_initializer`), `fhir-odoo`, and `eip-odoo-openmrs` |
| `ODOO_CLIENT_SECRET` | Keycloak and Odoo OIDC configuration |
| `ODOO_CLIENT_UUID` | stable Keycloak client identifier |
| `EIP_DB_PASSWORD_ODOO` | Odoo EIP management database |

Compose passes `ODOO_USER` and `ODOO_PASSWORD` to the Odoo container, and
`odoo_initializer` applies the pair to `base.user_admin` through the Odoo ORM
at startup (failing closed if only one of the two is set). Analytics does not
consume `ODOO_PASSWORD`; Kafka Connect uses its PostgreSQL connector role and
Flink uses `ODOO_DB_USER` / `ODOO_DB_PASSWORD`.

Materialization proves that the authoritative document is available; runtime
consumption is proven only when the application lifecycle reaches `ready`.

## Verification

Static checks (no Docker required):

```bash
python3 tools/check-deployment-secrets.py
bash tools/test-openbao-secret-lifecycle.sh
```

`tools/check-deployment-secrets.py` rejects missing lifecycle owners, tracked
secret literals in scanned source paths, duplicate secret generators, gateway
bypasses, undeclared materialization readers, and any private custody or
archive file present under `deploy/secrets/setup-state/`. The lifecycle test
fixture exercises fresh bootstrap under both `DEMO=true` and `DEMO=false`,
`extend-generated`, offline setup-state capture and manifest verification,
retired-command refusals, and Odoo credential wiring.

On the deployment host, verify running OpenBao status with:

```bash
bash deploy/srx-compose.sh secrets status
```

If you are verifying a running OpenBao instance against an optional offline
capture bundle, pass its explicit manifest path:

```bash
bash deploy/srx-compose.sh secrets verify-setup-state \
  --manifest /path/to/offline-capture/manifest.json
```

A fresh-host cold start (`build --cold`) prints `OPENBAO_SETUP_STATE=BOOTSTRAPPED`
(or `RESTORED` when restoring an optional offline capture). Subsequent builds
show `OPENBAO_SETUP_STATE=VERIFIED`.

## Failure handling

| Symptom | Required response |
|---|---|
| `OpenBao setup state drift` | An optional offline setup-state capture disagrees with running OpenBao. Reconcile intentionally via `extend-generated` and re-capture offline; never commit private captures to Git. |
| `setup-state file does not match its manifest` | An offline setup-state archive is corrupted or partially copied; restore it from your encrypted offline backup. |
| Custody file differs from local offline capture | Verify which custody set is authoritative before replacing. |
| `OpenBao audit volume exists without its data volume` | Partial manual removal; reset OpenBao state cleanly so `ensure` bootstraps or restores both volumes together. |
| `sealed=true` or static unseal timeout | Inspect `/opt/srx-his-secrets-state/openbao-static-seal.key` (must be root-owned `0400`, 32 bytes) and the `srx-his-openbao.service` journal. |
| AppRole login fails | AppRole custody files under `/opt/srx-his-secrets-state` do not match OpenBao. Restore custody from offline backup; never hand-create a role or secret ID. |
| Materialization absent | Rerun `sudo bash deploy/srx-compose.sh secrets ensure`, or repair the failed boot unit; application commands stay failed closed. |
| Historical command refused | Expected; use `ensure`, `init`, or `extend-generated`. |
| Application rejects a credential | Keep the stack down; do not add a setter, duplicate secret, or manual database mutation. |
