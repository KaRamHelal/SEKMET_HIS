# Analytics reconciliation and build efficiency

Date: 2026-08-28
Status: accepted
Authority: Project maintainers, HIS-0011 D24

## Decision

Correct five reproduced implementation defects without changing the intended
Ozone Analytics behavior, ownership or data contracts:

1. successful unchanged Analytics one-shots receive VPS-local, input-bound HMAC
   receipts and exit quickly on subsequent identical invocations;
2. Kafka topic setup moves from an inline per-topic loop to one source-owned
   reconciler that discovers current state once and changes only missing or
   retention-drifted declared topics;
3. Kafka's broker default retention becomes `31556736000` milliseconds, equal
   to the declared one-year topic retention;
4. the nonexistent `analytics/ozone-flink-jobs/development/connect` build input
   is removed without adding a replacement owner; and
5. Flink integration fixtures are not resolved or unpacked when production
   packaging explicitly skips tests, while normal test execution retains the
   fixtures.

Receipts contain only keyed digests and completion state. They include the
relevant source/configuration, active image inputs and OpenBao materialization,
are written atomically only after success and are bypassed only through the
existing `SRX_RECONCILE_FORCE=1` operator override. They never suppress
recreation of long-running Kafka Connect, Flink, Superset or worker services
when their image or environment changes.

A receipt hit additionally requires that one-shot's prior container to remain
`exited:0`. Missing, failed, changed or forced state invalidates old completion
evidence before the native owner runs, so a failed retry cannot be followed by
an incorrect skip. The canonical application reset removes the receipt tree;
receipts never replace Kafka, connector, Flink or database state.

Kafka reconciliation never deletes or recreates a topic and never changes
partitions, replication, cleanup policy, messages, offsets, Kafka Connect
internal topics or Debezium history. Missing declared data topics are created
with their existing one-partition, replication-one shape and one-year
retention; existing declared topics receive only a drifted retention repair.

## Acceptance boundary

Source checks and an inert affected-service candidate may proceed on the VPS.
No activation, deployment, reset, seed, cold reconstruction or retained-state
secret rotation is part of this correction. Runtime acceptance, when separately
authorized, requires unchanged connector/task and Flink-job health, exact
source/projection aggregate parity, available Superset datasets/dashboards,
persistent EIP/CDC state and one controlled end-to-end mutation.
