# Persistent state, seeding and recovery

## Why reconciliation exists

Database image initialization scripts run only when a volume is empty. Adding
Keycloak, Analytics or a new EIP management database to a retained deployment
does not rerun those scripts. Recreating containers therefore cannot provision
new roles or databases.

Repository reconciliation helpers are idempotent owners for both cold and warm
volumes. `tools/reconcile-d20-state.sh` coordinates generated configuration and
the Keycloak, EIP and Analytics database helpers. Optional database helpers are
included only when their family switch is true.

The coordinator runs helpers with their Compose dependencies intact. This is
mandatory on an empty cold deployment: PostgreSQL and MariaDB must be created,
started and healthy before helper hostnames can resolve. A warm deployment
reuses the already healthy database services. Never add `--no-deps` to the
helper invocation.

Use `SRX_RECONCILE_FORCE=1` only after an out-of-band restore or deliberate
retained-state repair invalidates evidence that the receipt cannot observe.

The four Analytics one-shots have independent receipts below
`$SRX_STATE_ROOT/reconciliation/analytics`. Ordinary `up -d` validates each
receipt against the active release and the previous exited-zero container;
unchanged owners return immediately without running Liquibase, Kafka topic
commands, connector PUTs or Superset initialization. `SRX_RECONCILE_FORCE=1`
invalidates those receipts before executing all four native owners. A failed
forced or changed-input run leaves no success receipt and must be corrected,
not skipped. The guarded golden reset already removes the complete
`reconciliation` tree; these receipts are optimization evidence and never CDC
offset, Kafka, Flink or database state.

## Secrets and passwords

OpenBao is the sole deployment-secret authority. Its source-built control plane
is independent of the application Compose project and persists in the protected
`srx-his-secrets` Raft volume. The application wrapper fails closed unless an
unsealed OpenBao document has been materialized mode 0600 at
`/run/srx-his/secrets/application.env`; tracked Ozone values are blank public
configuration, never fallback credentials.

The complete lifecycle and recovery procedure is
[OpenBao deployment-secret operations](openbao-deployment-secrets.md); this
section records only the state and seeding boundary.

Every `build` and `deploy-release` runs `secrets ensure` before loading the
environment, so a fresh host bootstraps OpenBao automatically without manual
unseal tokens or AppRole prompts. Operator commands:

```bash
bash deploy/srx-compose.sh secrets status
bash deploy/srx-compose.sh secrets ensure
bash deploy/srx-compose.sh secrets capture-setup-state --output <absolute-dir-outside-the-repo>
```

On a fresh host, `ensure` generates a 32-byte static seal key (`0400`),
initializes OpenBao, creates all declared KV v2 secrets and AppRole custody
under `/opt/srx-his-secrets-state` (respecting `DEMO=true|false`), materializes
`/run/srx-his/secrets/application.env` (`0600`), and installs
`srx-his-openbao.service` to auto-unseal and materialize on every boot. External AWS, SMTP, and SMS values stay empty by default until configured. The
guarded live reset removes OpenBao entirely and the next `build --cold`
bootstraps fresh local OpenBao state (or restores an optional offline capture).
`import-legacy`, `enable-auto-boot`, and `rotate` are retired historical
commands refused by the wrapper; `init` remains available for explicit
fresh-host bootstrap, and `extend-generated` adds any newly declared contract
keys. Retained-state credential mutation is not supported.

When `DEMO=true` (quick-evaluation default), OpenBao sets the two managed
development profiles (`SEKMET_TEST_PASSWORD` for `sekmettest` and
`SEKMET_HOSPITAL_ADMIN_PASSWORD` for `sekmet-50`) to their convenience
evaluation logins. When `DEMO=false` (production hardening in
`deploy/site.env`), OpenBao generates and preserves 40-character random
passwords for both accounts across rebuilds and disables sign-in autofill. The
complete `build` or `deploy-release` lifecycle reconciles both profiles through
existing owners.

Never place credentials in Git, command arguments, checkpoint prose, browser
traces or logs. Demo-data generation and patient seeding are not secret
lifecycle steps and are never invoked by these commands.

## Identity profiles

The release lifecycle runs identity reconciliation before the existing seeder,
which owns two exact profiles:

- `golden-test`: `sekmettest`, maximum access required for golden testing;
- `hospital-admin`: `sekmet-50`, broad hospital administration without
  developer, deployer, module, identity, SQL Lab, database or technical-role
  authority.

This idempotent account/role convergence is a fail-closed release gate after
retained realm/client and Authority organization reconciliation. The default
build and `deploy-release` run both profiles; operators must not reconstruct
that order with individual scripts. After an out-of-band managed credential
change, rerun `deploy-release` in the canonical live deployment. Passwords must
enter via the runtime environment.
The customer demo credential is fixed to username `sekmet-50` and password
`sekmet-50`; the password remains stored only under the canonical OpenBao key.
The exact direct and effective native authorization inventory is documented in
[SEKMET managed access profiles](../architecture/sekmet-managed-access-profiles.md).
After a managed role input changes, form the next release through the normal
lifecycle, make one fresh login to each enabled application, then run the
read-only verifier in the canonical live deployment. Golden acceptance consumes
that same evidence and never creates another deployment scope. The verifier
never substitutes for the seeder or mutates account state.

## Egyptian V2 manual lifecycle

Egyptian V2 is the sole active demo dataset and contains exactly 25 OpenMRS
patients. Demo generation never runs during build, activation, ordinary
`up -d`, restart, reset or golden verification. The Compose service is behind
the `manual-seed` profile with restart policy `no`.

### Application-first seed admissibility

The current accepted application owns its contracts and validation; Egyptian
V2 does not. Seed only fields, values, relationships, records and payloads the
current application accepts. If seed source contains additional or rejected
content, omit it from the seed. Never modify application behavior,
configuration, validation, database/schema, migrations, Hibernate behavior,
integrations or domain contracts to accommodate seed data.

A seed rejection is seed evidence, not proof of an application defect. Only a
defect independently reproduced through the owning current runtime can
authorize an application correction. Do not add compatibility aliases,
fallbacks or adapters for seed content.

The source-built demo-data service keeps
`KEYCLOAK_USER_CREATION_ENABLED=false`: `jdoe` is not part of clinical data
generation. The separately reconciled `sekmet-50` hospital-admin profile
remains the canonical golden login.

The native OpenMRS demo module owns a fixed 25-profile Egyptian cohort. It
uses four-part Arabic names, birth dates, a native OpenMRS identifier,
governorate and district from the native Egyptian Address Hierarchy, street,
telephone contact, parent/child links, age-appropriate vital signs, diagnoses,
appointments and case notes. Six current admissions occupy one native bed or
cot in each of the six hospital wards; two dialysis cases use the native
stations. Native TestOrders enter the existing SENAITE EIP; SENAITE creates
laboratory results. The seed never manufactures a completed laboratory Task or
a result in OpenMRS. Contacts are synthetic examples and must not be called.

The Egyptian hierarchy is a release-owned Address Hierarchy import. Its native
loader wipes the previous hierarchy on change. The release preflight requires
zero person addresses and zero address links before replacing the retained
Cambodian hierarchy, backs up the current native hierarchy, and fails closed
otherwise. Once Egypt is active, deploying a former Cambodian release is
refused by the same lifecycle. No independent SQL import is a seed mechanism.

Reset and seed are independent operator actions. Choose exactly the operation
needed:

```bash
# Read-only reset preflight.
bash tools/reset-egypt-v2-data.sh --check

# Destructive patient-domain reset across OpenMRS, Odoo, SENAITE and Analytics.
bash tools/reset-egypt-v2-data.sh --confirm RESET-EGYPT-V2-DATA

# Manual seed trigger; valid for zero demo-marked patients or an already
# complete V2 cohort, even when unrelated test patients exist.
bash tools/seed-egypt-v2.sh --confirm SEED-EGYPT-V2

# Read-only asynchronous convergence observation; the seed command also runs it.
bash tools/verify-egypt-v2-runtime.sh --wait
```

The reset first takes same-window database, filestore and EIP-home backups. It
then stops affected writers/consumers, uses each application's own reset owner,
clears Analytics projections and recreates only the two derived EIP management
stores and mounted CDC state. It verifies all four business stores are empty
and deliberately leaves affected services stopped. It never invokes seed.

The 2026-08-28 live reset reproduced a shell defect after all four business
owners were already empty: the EIP database step invoked POSIX `sh` while using
Bash-only `[[`. The remaining two database recreations and EIP-home clears were
completed manually from the same verified identities and backup. The source
now uses POSIX `case` validation; by Director instruction the destructive reset
was not rerun merely to retest that correction.

Before patient/demo seed, require the intended release to have reached `ready`
through `build` or `deploy-release`. Both EIPs must already be running with
persistent schema history. A zero demo-marked cohort may coexist with retained
non-demo test patients and their downstream records. Both offset files may
still be absent before the first captured event; the seed refuses asymmetric
or empty files and requires both offsets once either route has established one.
The seed refuses a partial 1–24 demo cohort and explicitly runs the
source-built authenticated Ozone `demo-data` service with `run --rm`. Its
wrapper waits for read-only convergence, without retrying, repairing or resetting.

The native `createIfNotExists` request counts only the existing `demo_patient`
marker, not unrelated patients or incomplete visits. When all 25 marked patients
already exist, rerunning it creates zero patients and cannot repair missing
clinical graphs. Preserve partial data for evidence;
do not bypass the partial-state guard or reset it without an explicit operator
decision.

OpenMRS generation is asynchronous. Container exit is not completion evidence.
The native scheduled task owns its requested patient count; the one-shot does
not race it by clearing a global property. A task error fails the one-shot,
and the seed command runs the read-only verifier before reporting success.
The verifier reports changing owner counts, permits at most 45 minutes
of total generation and fails after five minutes without progress. It requires
25 complete Egyptian OpenMRS patients, 25 Odoo projections, the order-driven
SENAITE subset, source-equal Analytics facts, running Analytics jobs/connectors
and persistent EIP state.

The verifier does not delete or rewrite data, alter an EIP queue, restart or
stop a service, repair SENAITE catalogs or quarantine the runtime. A nonzero
unexplained event or retry count fails convergence and requires route diagnosis;
the verifier does not drain or delete it.

The corrected manual V2 run completed OpenMRS at 25 patients, 138 visits, 749
encounters and 2,946 observations. Its first convergence observation failed at
Odoo 0/25 because the EIP's configured OpenBao application credential had not
been applied to Odoo. A bounded live native-ORM proof changed authentication
from Boolean `false` to UID 2 and, without restarting the EIP, produced all 25
Odoo projections while its queue drained 616 to 0 with zero retries. This
proved the canonical Odoo startup correction recorded in decision 0011; the
manual command is not an operational seed or credential mechanism.

## EIP persistence and operational safety

The Debezium-backed EIP home volumes for the Odoo, SENAITE and Orthanc routes hold
offsets and schema history at the explicit paths `/eip-home/.offsets.txt` and
`/eip-home/.history.txt`. Relative filename defaults resolve below the
container's ephemeral `/eip-client` working directory. With `schema_only`,
losing either file creates a permanent propagation gap rather than a harmless
replay. The Orthanc pair additionally owns the atomic
`/eip-home/.orthanc-changes-cursor`: format version, Orthanc
`DatabaseServerIdentifier` and last committed native change sequence only. It
contains no clinical identifiers or retry payload.

Back up each EIP home together with MariaDB, PostgreSQL, Odoo filestore and
application data. An established Debezium-backed route requires both files to
be non-empty and compatible with the retained database/binlog position.
During first startup against genuinely empty application databases, nonempty
history with both offsets absent is the only accepted pre-event exception.

The SENAITE pair additionally owns
`/eip-home/.senaite-analysis-request.cursor`. The once-daily backup includes
`eip-home-senaite` and SENAITE blob storage, stops the pair before SENAITE and
resumes SENAITE before the pair. Restore OpenMRS database/complex Obs, SENAITE
database/blob, the pair database and EIP home as one compatible set, then use
the exact release or a compatible forward release so normal convergence reads
all owners back. Never restore only the cursor, reset offsets/cursor, delete
clinical evidence or reseed retained state.

When Orthanc is enabled, the existing Restic owner additionally treats its
SQLite index and DICOM objects in `orthanc-db` as one volume and includes
`eip-home-orthanc`. It stops `eip-openmrs-orthanc` before `orthanc`, takes the
MariaDB dump and both mounted-volume copies in one Restic snapshot, then starts
Orthanc before the EIP. A backup failure still attempts the reverse-order
restart and remains a failed backup; it must never leave a successful receipt
for a partial snapshot.

Restore `orthanc-db`, OpenMRS MariaDB and `eip-home-orthanc` as one compatible
set. Never copy or reset only the cursor or Debezium files. On normal start,
the pair validates cursor format, server identity, tail position and change
continuity, reconciles active Imaging Orders/worklists and atomically seeds
only when validation requires it. An unstable head event or failed attachment
readback deliberately leaves its sequence uncommitted for the durable next
poll; operators must not force the cursor past it.

The scheduler runs this coherent backup once daily at 04:00
`Africa/Cairo`. The current stop-the-world implementation makes PACS briefly
unavailable and delays the polling EIP while it restarts. This accepted but
unresolved availability defect is tracked as
[PACS-KB-001](../knownbugs/pacs-cold-backup-outage.md); changing the cadence
does not close it. The scheduler and release lifecycle use the same lock, so a
backup defers while release work is active and release convergence waits for
an already-started backup.

Changes to these mechanics, the EIP routes, schemas, readers, direct/CDC
writers, reconcilers or migrators including Liquibase require the prior
authorization and propagation analysis in
`contracts/ozone-protected-boundaries.yaml`.

Queue emptiness is not a production availability contract. Do not block
deployment, stop clinical owners, or delete queue rows to force it. Diagnose
route lag and poison events using event age, table/key/correlation, retry state,
route logs and downstream business state. Recovery must preserve replayability
and idempotency. Direct modification of `debezium_event_queue` or
`sender_retry_queue` is unsupported.

MariaDB binlog retention must exceed the longest supported EIP outage. A
go-live retention decision must balance that recovery window against disk
capacity; do not remove the MariaDB-specific Debezium compatibility setting.

## Failure handling

A failed seed trigger or convergence observation leaves services and data where
their owners left them. Capture generator, OpenMRS and EIP evidence and pause.
Never retry automatically, wait on a queue to become empty, stop application
owners in response to queue state or enter a reset/resume loop.

If operators choose full state replacement rather than preservation, run the
manual reset once, repair any reproduced source defect, initialize the stack,
then invoke the manual seed once. In production these scripts remain explicit
maintenance operations; neither is part of deployment.

## Restore acceptance

A backup is accepted only after restoration into an isolated environment and
verification of:

- database and filestore consistency;
- EIP offsets/history and resumed CDC without gaps or duplicates;
- Keycloak realm/client/user state;
- Analytics connectors, jobs and datasets;
- the active release manifest and compatible application images;
- representative W1-W6 correlated records.

Restoration is a destructive golden lane and must never be exercised against
the customer milestone deployment.
