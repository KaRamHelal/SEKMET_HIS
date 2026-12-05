# Analytics architecture

Ozone Analytics is active. Superset is the only public surface; PostgreSQL,
Redis, Kafka, Kafka Connect and Flink remain internal.

## Data path

OpenMRS and Odoo Debezium connectors publish changes into Kafka. Flink projects
those streams into flattened analytics tables. Superset reads approved datasets
from analytics PostgreSQL. Health is not established by a responding REST port:
connectors and tasks must be RUNNING, every declared Flink job must remain
RUNNING, and expected datasets must contain correlated records.

The Odoo connector captures every Odoo `public` table except the import
wizard's scratch tables (`table.include.list` `public\.(?!base_import_).*`).
`base_import_import` stores each uploaded file; the 6.2 MB drug catalogue
seed produced an 8.3 MB record, exceeding Kafka's 1 MB limit, which killed the
connector and, through its open snapshot transaction, blocked Odoo's startup
install. No Analytics source table is excluded.

`analytics-connect-setup`, which registers both connectors, waits for Odoo to
be healthy. Odoo's health check passes only once its registry has loaded
(`/web/login?no_autologin=1`), so the first Odoo snapshot never overlaps the
Odoo container's startup module update, whose schema changes allow only 15 s
of lock wait. A stuck Odoo is reported unhealthy and is recreated by the next
deployment instead of reused.

PostgreSQL Odoo CDC has one release-owned precondition. The existing
`analytics-db-reconcile` owner derives the complete Odoo source-table set from
the packaged flattening DSL, requires each native table to exist, converges it
to `REPLICA IDENTITY FULL` and reads that state back before Kafka Connect may
start. This is required by Flink's Debezium JSON consumer for complete update
and delete pre-images. On retained state the same owner removes only flattened
`sale_order_lines` keys that no longer exist in native Odoo; it never creates,
updates or deletes Odoo business data. A cold Analytics database has no
destination table yet and therefore has no orphan cleanup to perform.

The current streaming image declares fifteen parallelism-one jobs and twenty
logical TaskManager slots. The slots prevent `NoResourceAvailableException`;
the TaskManager process memory is allocated once, not multiplied by slot count.
Docker health is state-aware and rejects missing/restarting jobs.

## One-shot and topic reconciliation

Four terminating owners prepare the retained Analytics stack:
`analytics-migration`, `kafka-setup`, `analytics-connect-setup`, and
`superset-init`. The deployment wrapper binds each owner to a separate
host-local, input-bound HMAC reconciliation receipt covering its
source/configuration, relevant active image ID, declared environment, and
OpenBao materialization. An unchanged receipt is trusted only while that
owner's previous container is still `exited:0`. Changed, missing, failed, or
forced state invalidates the old receipt before the native command runs; only a
new zero exit records mode-0600 success atomically. The receipt gate never
applies to Kafka, Kafka Connect, Flink, Superset web, or the Superset worker.

`analytics-db-reconcile` remains the shared database reconciliation helper
rather than a fifth Analytics one-shot. Its input-bound HMAC receipt covers
the helper, Compose binding, active Analytics image, and OpenBao
materialization. This keeps database/CDC preconditions in their existing owner
and prevents a second synchronization path.

The `analytics-connect-setup` receipt proves that the declared connector
configuration completed; it is not evidence that a long-running task survived
a later database recreation. After all release-owned database and Compose
convergence, the normal lifecycle therefore reuses that setup image in its
internal recovery mode. It reads both native status documents, requests
Kafka Connect's failed-instance restart only for `FAILED` connectors/tasks and
waits boundedly for every connector and task to be `RUNNING`. The operation
does not delete connectors, replication slots, publications, topics or offsets
and its `--rm` container leaves no additional runtime owner.

Kafka topic setup lists and describes state once. It creates only missing
topics from `ANALYTICS_CREATE_TOPICS`, with the existing one-partition,
replication-one shape and one-year retention (`31556736000` ms), then alters
only a drifted `retention.ms` on those declared data topics. It never deletes
or recreates a topic and never edits partitions, replication, messages,
offsets, Connect internal topics, or Debezium history. The broker default is
also one year (`31556736000` ms), so future topics that inherit the default do
not fall back to seven days.

## Superset execution family

Superset web, initialization and worker use the same source-built image from
vendored Apache Superset and the pinned Mekom/Ozone SSO overlay plus SEKMET patches.
The worker is required for asynchronous queries and Celery tasks even while
scheduled alerts/reports remain disabled.

Redis databases and prefixes are separated for OAuth logout tokens, cache,
Celery broker and Celery/SQL Lab results. Keycloak client-role claims map
`sekmet-50` to the supported Hospital Administrator authoring role without SQL
Lab, database, security-role or identity administration.

## Acceptance

Analytics acceptance requires:

- running OpenMRS and Odoo connectors and tasks;
- `REPLICA IDENTITY FULL` on every packaged Odoo Analytics source table;
- all declared Flink jobs running without restart loops;
- complete expected tables and current mutation semantics;
- published SEKMET dashboards and charts visible to the intended role;
- no external Scarf, telemetry, remote-font or vendor browser request.

SSO success, Superset health or an imported dashboard alone does not establish
data correctness.
