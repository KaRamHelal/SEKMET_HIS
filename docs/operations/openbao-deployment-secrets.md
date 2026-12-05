# OpenBao deployment-secret operations

## Authority and scope

OpenBao KV v2 is the sole deployment-secret authority. The executable
inventory is [`contracts/deployment-secrets.yaml`](../../contracts/deployment-secrets.yaml),
not an environment sample, Compose file or this runbook. It currently declares
38 generated values and 5 optional external-provider values. Five generated
client UUIDs are stable identifiers and are not rotated with passwords.

The supported lifecycle has one owner and one gateway:

| Responsibility | Canonical owner |
|---|---|
| Key inventory and classification | `contracts/deployment-secrets.yaml` |
| Value generation, validation and KV operations | `tools/openbao-secrets.py` |
| Operator command gateway | `bash deploy/srx-compose.sh secrets ...` |
| Application environment gateway | `deploy/srx-compose.sh` |
| Transient application input | `/run/srx-his/secrets/application.env` |
| Static authority audit | `python3 tools/check-deployment-secrets.py` |

No application, seed program, migration, database helper or env-substitution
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
root token, and materializes `/run/srx-his/secrets/application.env` (mode `0600`).

When `DEMO=true` (the default quick-evaluation profile), the two managed test
logins (`sekmet-50` and `sekmettest`) keep their fast-test initial passwords so
evaluators can sign in immediately after deployment. For production hospital
deployments, set `DEMO=false` in `deploy/site.env` and rotate all credentials
before admitting clinical data.

If an organization optionally maintains a private offline setup-state capture
bundle outside Git (and stages it into gitignored `deploy/secrets/setup-state/`
only during an offline host restore—never leaving files there during static CI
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
| Optional private `setup-state/manifest.json` present | verify files against the manifest, restore or verify custody and volumes, verify document version and sha256, materialize `application.env`; prints `OPENBAO_SETUP_STATE=RESTORED` or `VERIFIED` |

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
| AppRole role ID | `/opt/srx-his-secrets-state/openbao-role-id`, 0644 | generated locally during fresh bootstrap |
| Static seal key | `/opt/srx-his-secrets-state/openbao-static-seal.key`, root 0400, 32 bytes | generated from `/dev/urandom` during fresh bootstrap |
| AppRole secret ID | `/opt/srx-his-secrets-state/openbao-approle-secret-id`, root 0400 | generated locally during fresh bootstrap |
| Boot owner | `/etc/systemd/system/srx-his-openbao.service` | `deploy/systemd/srx-his-openbao.service` |
| Lifecycle lock | `/opt/srx-his-secrets-state/lifecycle.lock` | excludes concurrent reset, deploy and capture |
| Materialization | `/run/srx-his/secrets/application.env` | transient, atomic, mode 0600 |

The golden reset removes the project, both volumes, the custody files, the
boot unit and the materialization after the application teardown, and proves
they are gone; the next `build --cold` bootstraps fresh local custody (or
restores an optional offline capture). The OpenBao image is preserved like every
other build output; `ensure` rebuilds it when absent.

## Boot

`srx-his-openbao.service` runs `bash deploy/srx-compose.sh secrets boot` on
every host start: it validates both custody files, starts OpenBao, waits for
static auto-unseal, and materializes `/run/srx-his/secrets/application.env`
(running `verify-setup-state` when an optional offline `setup-state/manifest.json`
is present, or `wait-unsealed` + `materialize` on standard fresh-bootstrapped
hosts). The container copies the seal key into private tmpfs before dropping
privileges. Invalid or absent custody, or manifest drift, fails boot closed.

The application wrapper loads imported Ozone public/bootstrap configuration,
then `deploy/golden.env`, then the OpenBao materialization. The last file is
the sole credential override; sample credentials are never a fallback.

Never print or copy the materialization. Check only metadata:

```bash
stat -c 'mode=%a bytes=%s owner=%U:%G' \
  /run/srx-his/secrets/application.env
```

## Extending contract keys & offline captures

To add newly declared contract keys or capture an offline backup of OpenBao:

```bash
bash deploy/srx-compose.sh secrets extend-generated
bash deploy/srx-compose.sh secrets capture-setup-state \
  --output /opt/srx-his-secrets-state/captures/<UTC-stamp>
bash deploy/srx-compose.sh secrets verify-setup-state \
  --manifest /opt/srx-his-secrets-state/captures/<UTC-stamp>/manifest.json
```

`extend-generated` adds only contract keys absent from the document,
preserves every existing value byte for byte, removes only the ten recognized
retired ERPNext/OpenELIS keys, converges the two managed development logins
only when `DEMO=true` (leaving randomized production passwords untouched when
`DEMO=false`), and writes with compare-and-set. `capture-setup-state` stops
OpenBao briefly for cold copies of both volumes and custody files, restarts it
(also on any failure), proves the document unchanged, and writes `manifest.json`.
Store any captured setup-state bundle strictly offline (never commit
`deploy/secrets/setup-state/` to Git; `tools/check-deployment-secrets.py` fails
closed if private OpenBao custody or archive files are committed).

## Custody and offline backups

Host root owns the static seal key (`/opt/srx-his-secrets-state/openbao-static-seal.key`)
and AppRole secret ID (`/opt/srx-his-secrets-state/openbao-approle-secret-id`);
neither enters the application environment. Store offline backups of the static
seal key, recovery key, and OpenBao volume snapshots in an encrypted, restricted
location (directories `0700`, files `0600`) separate from the deployment host.
Never copy the transient `/run/srx-his/secrets/application.env` materialization
into Git, documentation, shell history, or screenshots.

## Historical commands

`import-legacy`, `enable-auto-boot` and `rotate` are historical VPS migration
commands. Use `bash deploy/srx-compose.sh secrets ensure` (or `secrets init` for
an explicit fresh bootstrap) and `secrets extend-generated` for normal lifecycle
operations.

## Golden development logins

Both managed identities have one canonical password in OpenBao:
`sekmettest` uses `SEKMET_TEST_PASSWORD=sekmettest`, and `sekmet-50` uses
`SEKMET_HOSPITAL_ADMIN_PASSWORD=sekmet-50`. They are part of the setup state;
`extend-generated` converges them to the managed-profile usernames before a
capture. The complete `build` or `deploy-release` lifecycle consumes the
materialization and reconciles both profiles in order.

## Odoo credential path

Odoo is included in the same authority and has no standalone post-deployment
password setter. Its canonical inputs are:

| OpenBao key | Consumer boundary |
|---|---|
| `ODOO_DB_PASSWORD` | PostgreSQL Odoo role and Odoo database connection |
| `ODOO_MASTER_PASSWORD` | env-substitution to Odoo `admin_passwd` |
| `ODOO_PASSWORD` | Odoo `base.user_admin` through the native initializer, FHIR facade and EIP identity |
| `ODOO_CLIENT_SECRET` | Keycloak and Odoo OIDC configuration |
| `ODOO_CLIENT_UUID` | stable Keycloak client identifier |
| `EIP_DB_PASSWORD_ODOO` | Odoo EIP management database |

### Discovered wiring defect and correction

The initial OpenBao implementation generated `ODOO_MASTER_PASSWORD`, while the
imported Odoo template still requested the unrelated name `MASTER_PASSWORD`
and Compose did not inject the canonical key into env-substitution. Presence in
the 50-key materialization therefore did not prove consumption. This defect was
reported directly when consumer tracing reproduced it.

Correction `29a5fbfdeb721b4e5a99dac1c6816906c8e6b067` passes
`ODOO_MASTER_PASSWORD` into env-substitution and changes Odoo's template to
consume `${ODOO_MASTER_PASSWORD}` directly. `MASTER_PASSWORD` is not retained
as an alias. The lifecycle fixture now fails if either side regresses.

Materialization proves that the authoritative document is available. Only a
reconstructed application proves each native owner accepted and uses its
input. Runtime consumption must not be claimed while the application is down.

### Application-user consumption proof

Compose passes `ODOO_USER` and `ODOO_PASSWORD` to the Odoo container. The
source-built `odoo_initializer` applies the pair through Odoo ORM to the
canonical `base.user_admin` record during startup. It skips only when both
values are absent for generic non-SRX use and fails when exactly one is absent.
It does not log the password, persist a fallback or introduce a standalone
password setter.

This path was accepted only after a live proof. Before the native ORM change,
the materialized OpenBao password returned Boolean `false` from Odoo XML-RPC.
After applying the same value to user ID 2, authentication returned integer UID
2; without an EIP restart, V2 Odoo projections advanced 0 to 25 and the event
queue drained 616 to 0 with zero retry rows.

Analytics does not consume `ODOO_PASSWORD`. Kafka Connect uses its PostgreSQL
connector credential and the Analytics jobs use `ODOO_DB_USER` plus
`ODOO_DB_PASSWORD`; both connectors stayed running throughout the live proof.

## Verification

Static, on the developer machine:

```bash
python3 tools/check-deployment-secrets.py
bash tools/test-openbao-secret-lifecycle.sh
```

The authority checker rejects missing lifecycle owners, tracked secret
literals outside the setup state, duplicate generators, gateway bypasses,
undeclared materialization readers, and a setup state whose files or key
count disagree with its manifest and contract. The lifecycle fixture covers
capture, the manifest, digest verification and drift, the verifying boot,
the historical refusals, the Odoo master-password wiring and native
application-user consumption.

On the VPS:

```bash
bash deploy/srx-compose.sh secrets status
bash deploy/srx-compose.sh secrets verify-setup-state
```

A fresh-host cold start (`build --cold`) prints `OPENBAO_SETUP_STATE=BOOTSTRAPPED`
(or `RESTORED` when restoring an optional offline capture). Subsequent builds
show `OPENBAO_SETUP_STATE=VERIFIED`. Runtime consumption is proven only by the
application lifecycle reaching ready.

## Failure handling

| Symptom | Required response |
|---|---|
| `OpenBao setup state drift` | An optional offline setup-state capture disagrees with running OpenBao. Reconcile intentionally via `extend-generated` and re-capture offline; never commit private captures to Git. |
| `setup-state file does not match its manifest` | An offline setup-state archive is corrupted or partially copied; restore it from your encrypted offline backup. |
| `differs from the tracked OpenBao setup state` (custody) | A custody file on the host differs from the local offline capture; verify which custody set is authoritative before replacing. |
| `OpenBao audit volume exists without its data volume` | Partial manual removal; reset OpenBao state cleanly so `ensure` bootstraps or restores both volumes together. |
| `sealed=true` or static unseal timeout | Inspect `/opt/srx-his-secrets-state/openbao-static-seal.key` (must be root-owned `0400`, 32 bytes) and the `srx-his-openbao.service` journal. |
| AppRole login fails | AppRole custody files under `/opt/srx-his-secrets-state` do not match OpenBao. Restore custody from offline backup; never hand-create a role or secret ID. |
| Materialization absent | Rerun `sudo bash deploy/srx-compose.sh secrets ensure`, or repair the failed boot unit; application commands stay failed closed. |
| Historical command refused | Expected; use `ensure`, `init`, or `extend-generated`. |
| Application rejects a credential | Keep the stack down; do not add a setter, duplicate secret, or manual database mutation. |
