# Canonical OpenMRS OCL content

Status: accepted.

## Decision

OpenMRS owns the clinical concept dictionary. The pinned OCL exports — the
Reference Application content packages' collections together with the Ozone
distro's SEKMET CIEL collection — are immutable source inputs; the generated
composite SEKMET OCL bundle is their sole runtime import surface. Stable OCL
item `url` is the canonical identity, and the newest comparable item revision
wins independently for concepts and mappings. Collection version, archive path,
and lexical load order are never freshness authority.

The bundle builder fails closed on ambiguous chronology, divergent tied
revisions, missing canonical identity, unexpected inputs or counts, unresolved
mapping origins, or nondeterministic output. The resulting bundle is imported
sequentially by the native Ozone OCL importer with its existing transaction,
retry, validation, and synchronous Hibernate Search behavior unchanged. Runtime
threading, custom importer transaction wrapping, direct SQL loading, and
asynchronous indexing are not authorized.

## Ownership and propagation analysis

- **Persistent shape:** OpenMRS concept, name, description, answer/set,
  reference-term, and concept-map tables plus `openconceptlab_import` and
  `openconceptlab_item`. No custom schema or Liquibase change is introduced.
- **Writers and migrators:** OpenMRS and OCL services are the sole writers. The
  Initializer OCL loader is the install/update owner; no alternative seed,
  reconciler, or migration path is added.
- **Readers:** OpenMRS services, O3 clinical workflows, REST/FHIR projections,
  reports, and downstream CDC consumers read the resulting dictionary through
  their existing owners. No public contract or event shape changes.
- **Ordering and failure:** Concepts precede mappings. The native importer saves
  each concept or mapping through its existing service path, buffers OCL item
  metadata in groups of 512, and retains its established per-item error
  handling. The import remains idempotent by stable URL and item revision.
- **Retained state:** Matching bundle checksums skip ordinary restarts. A
  changed bundle triggers OCL reconciliation. Removing a source archive does not
  delete retained concepts; retirement requires an explicit decision.
- **Recovery:** Database state and Initializer checksum state are treated as one
  pair. Cold initialization removes both; ordinary restarts retain both. Partial
  resets or hand-edited checksum files are unsupported.
- **Verification:** Bundle structure, provenance manifests, and unit tests run
  statically; cold timing, first-import idempotency, no-second-import on restart,
  and clinical search checks run against a fresh cold deployment.

## Consequences

The runtime imports one deterministic composite bundle rather than overlapping
archives (48,837 items consolidated from 24 source archives). Build provenance
remains traceable through a sibling manifest recording every source digest and
collision resolution. No runtime seeding mechanic or database behavior is
altered to achieve the consolidation.
