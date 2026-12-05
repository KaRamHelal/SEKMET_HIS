# Source-built reproducibility and live-release authority

Status: accepted. Consolidates decisions D8, D36, D41-D49, D53 and D54.

## Decision

Application components ship from pinned in-tree source. Published application
packages and images cannot silently replace local owners. Ordinary locked
dependencies and OS/runtime base images remain permitted and classified.

The repository build graph computes content digests from the real inputs and
their dependencies. Scoped requests include every changed unit and affected
consumer. Maven, frontend and BuildKit caches accelerate this process but never
decide source or provenance.

A build creates an immutable candidate. Activation is separate and atomically
updates the VPS `live-stack.json` receipt. Every component records its exact
image ID, input digest, original source revision and origin release. The receipt
and referenced manifest are the only authority for what is live.

## Consequences

- Build success, Git HEAD, mutable tags, mtimes, generated output and container
  health cannot independently prove deployment identity.
- Builds use detached worktrees to freeze input while preserving the primary
  worktree for pushes and inspection.
- Current runtime-affecting input digests must match the active manifest before
  browser or propagation evidence is accepted.
- Source-to-reactor-to-runtime bytes must be adjacent and verifiable. Published
  same-version artifacts are not acceptable substitutes.
- Non-executing Maven packaging uses `-DskipTests`, not
  `-Dmaven.test.skip=true`, so required test JARs continue to exist.
- Optional families participate only when their explicit switch is true across
  reactor, assembly, image, Compose, reconciliation and verification owners.
