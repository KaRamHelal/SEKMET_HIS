# Protected EIP and persistent-data change control

Date: 2026-08-28  
Status: accepted  
Authority: Project maintainers, recorded in HIS-0011 D12

## Decision

Ozone EIP behavior and every assembled persistent-data boundary are protected
change classes. A developer task may not change them incidentally. Before
implementation begins, trusted `main` must contain an open, bounded maintainer
authorization in `contracts/ozone-protected-boundaries.yaml` that
identifies the task, intent, protected classes, allowed paths, authority record
and full analysis decision.

The analysis must cover ownership; database and persistent-state shape;
writers, readers and CDC consumers; initialization, reconciliation, seed/reset
owners and every migrator including Liquibase; complete upstream and downstream
propagation; retry, ordering, offsets and failure consequences; retained-state
migration and recovery; and bounded verification.

Protected task PRs are always maintainer-reviewed changes. The trusted PR policy
must reject an absent, closed, mismatched or path-exceeded authorization. The
task lifecycle records the authorization ID and carries it in the immutable PR
marker. A green check records conformance; it does not replace maintainer review.

## Bootstrap exception

`HIS-0011-PCA-001` is the one bootstrap exception. Project maintainers
explicitly authorized the contract, guard and bounded canonical restoration in
one manually reviewed HIS-0011 commit. Once integrated, later authorizations
must pre-exist on trusted `main`; a task cannot authorize itself in the same PR.

## Consequences

- Liquibase changelogs and mechanics are explicitly protected.
- ORM models, DAO/repository mappings, SQL, storage compose, EIP route/client
  behavior, offsets/history, seed/reset/reconcile tools, and database readers
  or migrators are protected even when a task is described as low priority.
- Ordinary documentation does not grant authorization.
- GitHub Free cannot prove a human's organizational title; the repository
  binds authority through the recorded decision and still requires manual
  promotion for the protected path.
