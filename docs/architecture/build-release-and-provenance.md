# Build, release and provenance

## Source closure

Application components are built from pinned in-tree sources. The application
component lock proves source ownership, active build participation and final
assembly. The network policy inventories every network-capable build unit and
distinguishes locked dependencies and OS/runtime inputs from application-source
escapes. Discovery may report unknown downloads; confirmation rejects them.

Repository presence alone does not prove an artifact is built or shipped.
OpenMRS OMODs and O3 bundles must be traced from their owning reactor/workspace
outputs into the final distro.

## Build graph

[`deploy/srx-compose.sh`](../../deploy/srx-compose.sh) is the sole build and
Compose entrypoint. [`deploy/stack-contract.json`](../../deploy/stack-contract.json)
defines build units, inputs and downstream dependencies. A requested scoped
target is a scheduling hint: changed units and all affected consumers are
folded into the candidate. An unchanged unit is reused only when both its input
digest and exact daemon image ID match the active manifest.

The wrapper creates a detached worktree at one exact revision for every build.
This is an immutable snapshot, not a second branch or an alternate source of
truth. It prevents a concurrent push from changing files underneath BuildKit.
One invocation builds that revision exactly once. If primary HEAD advances
during the build or deployment, the invocation continues through readiness
from its exact detached snapshot. It never follows the new HEAD, cancels the
snapshot release or starts another build implicitly. A later revision requires
a separate explicit build invocation.

## Maven reactor

The root reactor builds the application modules, Ozone distro, runtime bundle
and EIP routes together. Current build authority is:

- Maven 3.9.16/Resolver 1.9.27 on Java 17;
- four reactor threads for production packaging;
- four reactor threads when tests execute;
- native Maven fail-at-end reactor behavior, so every non-impacted module
  completes while the aggregate still fails after collecting all failures;
- `-DskipTests` for non-executing packaging, never
  `-Dmaven.test.skip=true`, because downstream modules consume attached test
  JARs;
- dependency-aware module fingerprints for production source, test source,
  POM ancestry and local producer closure;
- exact reactor target bytes for source-owned OMOD/ZIP consumers.

The Maven repository and persistent `/work` cache are BuildKit cache mounts.
`.m2-distro-repo` is a separate exported repository consumed by the OpenMRS
image and must never be substituted with host `~/.m2`.

Production packaging remains entirely inside BuildKit. Test mode uses the same
`deploy/srx-compose.sh build-check runtime-artifacts` owner but executes Maven
in one disposable Docker-capable toolchain container outside BuildKit. The
container uses the pinned Maven/Java base, copies only the pinned Docker CLI,
mounts the existing exact detached snapshot at the same absolute host and
container path, uses host networking and mounts only the Docker socket plus its
cache-root Maven repository. The same-path invariant preserves Flink's native
absolute bind sources when Testcontainers asks the host daemon to create
sibling containers; the socket is never exposed to a BuildKit `RUN`.

The diagnostic first runs the complete OpenMRS EIP and Flink owners with their
reactor dependencies, preserving both terminal results. Both must pass before
one complete Orthanc-enabled root reactor runs. Native fail-at-end remains the
result collector, and any Maven phase, retained container/network, cleanup or
snapshot-mutation failure keeps the aggregate non-zero. This qualification
builds no runtime image and forms no release candidate.

The curated Maven input boundary also owns every repository file copied by
`collect-runtime-artifacts.sh`: reconciliation helpers, proxy/branding assets,
logging configuration and optional-family runtime configuration. Adding a
collector input without adding it to `maven-input-paths.sh` is a source-closure
defect; a cold context must fail rather than fall back to the VPS checkout.

## Frontend build

The root Yarn 4 workspace resolves local O3 framework and application packages.
Turbo builds package-native outputs with a production package concurrency of
five. Test files and mocks are excluded from production build input hashes;
package source changes invalidate their actual package and dependent tasks.
The root lockfile is resolved through Turbo's native workspace dependency
graph, not declared as a global input: a dependency/lock change invalidates
the owning package and consumers while an unrelated package keeps its exact
task hash. `.yarnrc.yml` remains global because it changes resolution policy.

Dependency metadata and build-tool contexts are content-addressed outside the
worktree. Ordinary source or branding changes do not invalidate the dependency
install layer. The final SPA is assembled and packed from local workspace
outputs; a registry package with the same name is not an acceptable fallback.
D142 deliberately adds no tarball cache mount: the existing parallel packer
remains the one assembly owner and the existing Turbo mount is the only cache
affected by this correction.

## Maven reactor selection

The persistent Maven lineage owner emits the production/test-invalidated
project closure before the one T4 package invocation. The reactor uses `-pl`
for that exact closure plus the four mandatory Ozone packaging projects;
unchanged dependencies resolve from the already verified persistent local
repository. An absent, malformed or old-schema lineage marker selects the
complete reactor. Only invalidated OMOD archives and staging directories are
removed; unrelated module outputs remain reusable.

## BuildKit and cache lifetime

The managed `srx-his` builder bounds cross-image parallelism. Expensive Maven,
Yarn/npm, pip, Turbo and compiler cache mounts have stable identities and no
age expiry. Ordinary BuildKit results have a stricter lifetime: only records
touched by the last successful exact detached release build, plus their
recursive parents, remain eligible for the next build. The immutable release
plan submits changed units with normal outputs and reused enabled units with
cache-only outputs in that same concurrent build job set. A record's age,
release ancestry and module name do not affect eligibility.

The release build snapshots BuildKit immediately before and after those jobs
and atomically records the retained closure beside its manifest.
`tools/srx-gc.sh cache-compact` only removes the recorded complement by exact
record ID, child before parent. It never reads Git, acquires the source lock,
invokes Compose/Bake or creates cache. Docker-shared/in-use records and
cumulative dependency and compiler cache mounts remain protected. A missing
retained record fails closed before further deletion. The daily collector may
retry the same recorded sweep when free space crosses its warning threshold;
each later successful exact build replaces the closure, so a disabled, replaced
or removed module needs no module-specific cleanup rule and no history scan.
BuildKit native GC remains disabled because age and pressure policies cannot
express this exact current-graph boundary.

Use [`tools/srx-gc.sh`](../../tools/srx-gc.sh) only. Broad Docker pruning can
delete protected caches, active/rollback images or application data. A cache is
performance evidence, never dependency or provenance authority.

Accepted golden receipts additionally protect their exact local release from
project GC even after it leaves the active/ordinary rollback window.

## Candidate, deployment and live truth

```mermaid
flowchart LR
    Source[Clean exact source revision] --> Plan[Dependency-complete release plan]
    Plan --> Build[Build or verified image reuse]
    Build --> Candidate[Immutable candidate manifest]
    Candidate --> OptOut{build-only?}
    OptOut -->|yes| Inert[Inert candidate]
    OptOut -->|no| Deploy[Lifecycle-owned exact-snapshot deployment]
    Inert --> Existing[deploy-release selects existing candidate]
    Existing --> Deploy
    Deploy --> Select[Compare effective service fingerprints]
    Select --> Odoo[PostgreSQL gate and conditional Odoo addon upgrade]
    Odoo --> Live[Selective or fail-closed full Compose convergence]
    Live --> Reconcile[All release-owned retained-state convergence]
    Reconcile --> Runtime[Proxy restart and complete readiness proof]
```

Release-forming `build` owns the default development lifecycle through
readiness. It forms the immutable candidate and dispatches the same exact
`deploy-release` convergence implementation used for existing-release
adoption and rollback. That implementation selects the candidate from its
recorded source snapshot, gates PostgreSQL, upgrades the complete effective
Odoo addon set only when its backed-up state receipt differs, performs the
selected Compose convergence and required conditional Created-service pass, runs every
release-owned retained-state owner in its fixed order, restarts the proxy and
passes the complete release, provenance, OpenMRS, D20 and O3 readiness proof.
The retained-state owners include D20, Ozone Analytics, the native SENAITE
profile, realm/client identity, the exact-digest Authority organization and
both protected managed profiles. Operators never reconstruct this sequence
with module upgrades or reconcilers.

`--deployment-test` is a collection policy inside this same owner, not another
release path. It gives each selected BuildKit/Compose target and existing
convergence/readback step a named result. The Orthanc image is one bake
target, so in this mode every `build-*` stage of its Dockerfile is first solved
independently as a cache-only result (the shared framework producer first) and
recorded as its own `build-orthanc-owner-<stage>` gate (HIS-0032 D5). Dependencies remain serial and
mutation-safe; an unsafe descendant is blocked by the first failed root while
unrelated branches continue. The ledger is atomically finalized in the
existing state history. Candidate completeness, exact-source activation,
retained-state ownership and the terminal `ready` rule are unchanged: any
failed or blocked required gate is a failed release. Ledger-only private file
permissions are scoped to that write and cannot alter later release-artifact
permissions. An enabled held EIP is started and converged through its existing
owner before release-status, provenance or D20 may report the topology; O3
readiness remains an independent proxy-dependent branch.

The release lifecycle has no manual secret prerequisite, including on a fresh
host. Before loading any environment, every `build` and `deploy-release` runs
`secrets ensure`: on a fresh host it generates a new static seal key,
initializes OpenBao, creates all declared KV v2 secrets and AppRole custody
under `/opt/srx-his-secrets-state` (respecting `DEMO=true|false`), materializes
`/run/srx-his/secrets/application.env` (`0600`), and installs
`srx-his-openbao.service`. On subsequent runs it starts, auto-unseals, extends
any new contract keys, and materializes automatically.

`build --build-only` is the sole inert opt-out; `build-check` remains
diagnostic and creates no candidate. An intentionally inert candidate,
rollback or recreation of an accepted Golden release proceeds only through
`deploy-release <release-id>` in the canonical live scope. Direct `activate`
is prohibited and cannot constitute a deployment or Golden result.

The lifecycle atomically selects one completed manifest and materializes a
release-scoped runtime copy of its immutable distro. `env-substitution` may
write only that derived copy; the release template remains byte-stable
evidence. Source-owned runtime scripts, proxy configuration, branding and
logging configuration are carried inside the artifact bundle, never mounted
from the moving primary worktree. The active receipt records image IDs, input
digests, origin revisions and observed runtime state. One release may
truthfully reuse components originally built by older releases.

Activation replaces the complete derived runtime tree, including when the
same release is selected again. Before mutation, the lifecycle compares each
rendered service's normalized runtime model, immutable image ID and exact
release-distro bind content with the last observed runtime. Matching services
keep their containers; changed services are force-recreated and rebound to the
new tree. When the running release is selected again, its tree is replaced at
the same path, so every service with a bind mount into that tree is also
recreated (`runtime-tree-replaced`); a reused container would keep its mount on
the deleted tree. Missing legacy fingerprints, changed topology or container drift
falls back to the complete Compose convergence. The resulting observation
becomes the next comparison receipt only after the runtime is rendered and
observed.

The exact detached source remains present through the complete default
lifecycle. Primary source movement or edits after snapshot creation are
irrelevant to that immutable invocation: deployment and verification continue
from the snapshot and successful readiness returns zero. A real release-gate
failure records the exact failing gate and retains state for diagnosis; no
automatic application or persistent-data rollback is performed.
Golden reconstruction therefore requires matching current input digests and
exact image IDs while preserving, rather than rewriting or rejecting, their
recorded older origin revisions.

That active manifest is also the sole classifier for locally built release
images. It covers Compose and Bake executors equally; absence of a Compose
`build:` stanza never turns a manifest-owned `srx-his/*` image into an upstream
dependency. Upstream images remain a separate class and must be digest-pinned.

Before browser or propagation evidence is accepted, compare current
runtime-affecting build inputs with the active manifest. Any mismatch makes the
baseline stale and requires a complete dependency-correct candidate. Git HEAD,
mutable tags, mtimes, generated `deploy/distro`, compilation success and
container health are insufficient individually.

## Golden freeze

Golden is a verified and explicitly accepted state of the one canonical live
deployment, not a deployment scope. The accepted source commit, manifest,
distro, immutable image digests, versioned receipt and evidence Git tag make
the result durable when its containers are stopped. Only the single canonical
live deployment (`ozone-docker-compose` under `/opt/srx-his-state`) is
supported; creating a second parallel state/database stack is unsupported.

HIS-0011 direct acceptance targets the live SRX-HIS project. Ordinary live
volume-destructive `down` commands remain prohibited. The sole exception is
the exact-confirmation golden orchestrator, which first captures evidence
outside the state root and validates the expected source/release before it
removes only SRX-HIS application containers, volumes, networks, active runtime
selection and reconciliation receipts. Completed releases, source images,
dependency contexts, build worktrees, the dedicated builder and BuildKit cache
are protected and compared before/after reset. OpenBao, TLS/edge inputs and
co-hosted projects are outside the application delete set.

The accepted baseline has two Git revisions: the application source revision
that produced the candidate and the later evidence-only revision. Capture fails
if the latter changes any build-unit input digest. It records all immutable
distro files, sanitized topology/environment-key metadata and explicit test,
runtime and browser evidence without secret or patient/business values.

Accepted default images are pushed from the VPS to the explicitly selected
immutable `ghcr.io/sekmet-his/srx-his-<unit>:<golden-id>` identity. Per-unit receipts bind local
image IDs to verified remote digests and permit safe resume; an unreceipted
existing tag is a conflict. GHCR is archival evidence, never a source fallback
for source builds. The final cache-backed candidate is compared with the prior
completed candidate through the existing golden baseline owner using exact
build inputs/images/artifacts and sanitized topology including mount ownership.
