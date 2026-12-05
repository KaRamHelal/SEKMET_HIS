# Protected EIP and persistent-data change control

Date: 2026-08-28  
Status: accepted

## Decision

Ozone EIP behavior and every assembled persistent-data boundary are protected
change classes and must not be modified incidentally. Changes touching paths
listed in `contracts/ozone-protected-boundaries.yaml` require deliberate
maintainer review and a written impact analysis covering:

- ownership, database schema, and persistent-state shape;
- writers, readers, and CDC consumers; initialization, reconciliation,
  seed/reset owners, and every migrator including Liquibase;
- complete upstream and downstream propagation, including retry, ordering,
  offsets, and failure consequences;
- retained-state migration, recovery, and bounded verification.

`tools/check-protected-boundaries.py` verifies contract integrity as part of the
static CI suite. A green static check verifies contract schema consistency; it
does not replace maintainer architectural review.

## Consequences

- Liquibase changelogs and database migration mechanics are explicitly
  protected.
- ORM models, DAO/repository mappings, SQL, storage Compose definitions, EIP
  route/client behavior, CDC offsets/history, seed/reset/reconcile tools, and
  database readers or migrators remain protected regardless of task size.
- Documentation updates alone do not authorize protected-boundary changes.
