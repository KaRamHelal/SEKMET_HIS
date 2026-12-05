# Protected EIP and persistent-data change control

Date: 2026-08-28  
Status: accepted  
Authority: Project maintainers, recorded in HIS-0011 D12

## Decision

Ozone EIP behavior and every assembled persistent-data boundary are protected
change classes and should not be modified incidentally. Changes touching paths
listed in `contracts/ozone-protected-boundaries.yaml` require deliberate
maintainer review and a written impact analysis covering:

- ownership; database and persistent-state shape;
- writers, readers and CDC consumers; initialization, reconciliation, seed/reset
  owners and every migrator including Liquibase;
- complete upstream and downstream propagation; retry, ordering, offsets and
  failure consequences;
- retained-state migration, recovery, and bounded verification.

`tools/check-protected-boundaries.py` verifies contract integrity as part of the
static CI suite. A green static check verifies contract schema consistency; it
does not replace maintainer architectural review.

## Consequences

- Liquibase changelogs and mechanics are explicitly protected.
- ORM models, DAO/repository mappings, SQL, storage compose, EIP route/client
  behavior, offsets/history, seed/reset/reconcile tools, and database readers
  or migrators are protected even when a task is described as low priority.
- Ordinary documentation does not grant authorization.
- GitHub Free cannot prove a human's organizational title; the repository
  binds authority through the recorded decision and still requires manual
  promotion for the protected path.
