# Canonical OpenMRS OCL content

Date: 2026-08-28
Status: accepted
Authority: Project maintainers, recorded in HIS-0011 D15; input set amended by HIS-0020-D-199

## Decision

OpenMRS owns the clinical concept dictionary. The pinned OCL exports — the
Reference Application content packages' collections and, since HIS-0020-D-199,
the Ozone distro's SEKMET CIEL collection — are immutable source inputs; the
generated SRX OCL bundle is their sole runtime import surface. Stable OCL item `url` is the
identity, and the newest comparable item revision wins independently for
concepts and mappings. Collection version, archive path and lexical load order
are never freshness authority.

The build fails on ambiguous chronology, divergent tied revisions, missing
canonical identity, unexpected inputs or counts, unresolved mapping origins,
or nondeterministic output. The bundle is imported sequentially by the native
Ozone OCL importer with its existing transaction, retry, validation and
synchronous Hibernate Search behavior unchanged. Runtime threading, importer
transaction wrapping, direct SQL loading and asynchronous indexing are not
authorized.

Project maintainers waived the prior-trusted-main sequencing rule for bounded
authorization `HIS-0011-PCA-002` and permits its authority record and
implementation in one manually reviewed commit. This waiver does not extend to
another protected path or later OCL change.

## Ownership and propagation analysis

- **Persistent shape:** OpenMRS concept, name, description, answer/set,
  reference-term and concept-map tables plus `openconceptlab_import` and
  `openconceptlab_item`. No schema or Liquibase change is made.
- **Writers and migrators:** OpenMRS/OCL services are the only writers. The
  Initializer OCL loader is the install/update owner; no alternative seed,
  reconciler or migration path is added.
- **Readers:** OpenMRS services, O3 clinical workflows, REST/FHIR projections,
  reports and downstream CDC consumers read the resulting dictionary through
  their existing owners. No public contract or event shape changes.
- **Ordering and failure:** concepts precede mappings. The native importer saves
  each concept or mapping through its existing service path, buffers OCL item
  metadata in groups of 512, and retains its established per-item error
  handling. The import remains idempotent by stable URL and item revision.
- **Retained state:** matching bundle checksums skip ordinary restarts. A changed
  bundle invokes OCL reconciliation. Removing an archive does not authorize
  deleting retained concepts; retirement requires a separate decision.
- **Recovery:** database state and Initializer checksum state are treated as a
  pair. Cold reconstruction removes both; ordinary lifecycle retains both.
  Partial reset or hand-edited checksum state is unsupported.
- **Verification:** source/bundle structure and focused unit tests may run on a
  warm VPS. Cold timing, first seed, no-second-import and clinical/search checks
  require a separately authorized HIS-0011 reconstruction.

## Consequences

The runtime imports one deterministic composite rather than overlapping
archives: 24,872 items from 23 archives at acceptance, 48,837 items from 24
archives since HIS-0020-D-199. Build provenance remains traceable through a sibling
manifest containing every source digest and collision decision. No runtime
seeding mechanic or database behavior is changed to obtain the consolidation.
