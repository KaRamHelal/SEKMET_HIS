# Source-built reproducibility and live-release authority

Status: accepted.

## Decision

Application components ship from pinned in-tree source. Published application
packages and images cannot silently replace local owners. Ordinary locked
dependencies and OS/runtime base images remain permitted and classified.

The repository build graph computes content digests from the real inputs and
their dependencies. Scoped builds include every changed unit and affected
consumer. Maven, frontend, and BuildKit caches accelerate builds but never
decide source or provenance.

A build creates an immutable release candidate. Activation is separate and
atomically updates the deployment host's `live-stack.json` receipt. Every
component records its exact image ID, input digest, source revision, and origin
release. The active receipt and referenced release manifest are the sole
authority for what is running.

## Consequences

- Build success, Git `HEAD`, mutable tags, mtimes, generated output, and
  container health cannot independently prove deployment identity.
- Builds use detached worktrees to freeze inputs while preserving the primary
  checkout for inspection.
- Current runtime-affecting input digests must match the active manifest before
  browser or propagation evidence is accepted.
- Source-to-reactor-to-runtime bytes must be traceable and verifiable.
  Published same-version artifacts are not acceptable substitutes for in-tree
  owners.
- Non-executing Maven packaging uses `-DskipTests`, not
  `-Dmaven.test.skip=true`, so required test JARs continue to exist.
- Optional component families participate only when their explicit switch is
  enabled across reactor, assembly, image, Compose, reconciliation, and
  verification owners.
