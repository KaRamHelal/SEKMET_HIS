# SRX OpenMRS module standard

This is the mandatory entry point for every SRX-owned or materially modified
OpenMRS OMOD. It records the lifecycle lessons learned from the first local
OMOD so later work does not repeat identity, load-order, packaging or runtime
evidence mistakes.

## Preserve native ownership

An OMOD extends OpenMRS; it does not authorize a second model merely because
Java makes one easy to add. Before implementation, identify the existing Core
or assembled-module service, metadata, privilege, role, REST resource and O3
consumer. Reuse native granularity. If the installed application lacks a
required primitive, record and omit the gap. Never invent application behavior
or broaden a role to make a seed, collection or test pass.

Persistent metadata belongs to one owner. Prefer Initializer for declarative
roles and metadata. A module activator must not silently repair or mutate
database state unless that behavior is explicitly decided, migrated, tested
and documented. Rollback cannot pretend persistent records disappear when an
OMOD is removed.

## Identity and dependency contract

Keep these identifiers distinct and verify each at its consumer:

- Maven coordinates identify reactor artifacts.
- `config.xml` `<id>` identifies the OpenMRS module.
- `config.xml` `<package>` is the Java package identity.
- `<require_module>` contains the dependency's OpenMRS package name, such as
  `org.openmrs.module.initializer`, not its Maven artifact ID.
- The dependency `version` is a compatibility floor and must match the
  repository-pinned assembled version.

A wrong dependency name leaves a valid OMOD present but unable to start. Module
file presence, image build success and HTTP health do not prove activation.

## Startup and ordering

Choose the lifecycle callback from the actual dependency boundary:

- `started()` runs when the module starts. Use it for bounded checks whose
  required modules are declared in `config.xml` and whose activators have
  completed.
- `contextRefreshed()` runs after the Spring application context refresh. Use
  it only for work that genuinely needs the refreshed context; do not use it as
  an undocumented ordering workaround.

Initializer file order is independent of OMOD dependency order. When one
Initializer file must override imported rows, use its domain's supported
`_order:<number>` column and prove final row ownership. Do not rename files,
duplicate a domain loader or add a second metadata path to influence order.

OpenMRS prepends each module's filter mappings as that module loads, so filter
*execution* order is the reverse of module *load* order: the module that loads
last has its filter run first. A `requires` edge forces the required module to
load (and register its filter) first — which makes the naive fix backwards: if
module A's filter must execute before module B's filter, giving B a
`requires A` edge forces A to load first, so A's filter registers first and
therefore runs *last*, the wrong way round. The correction is for A itself to
declare awareness of B (not a hard requirement), so that A loads *after* B and
A's filter is prepended last, running first. The dependency direction for load
order and the precedence direction for filter execution are opposite, and the
fix belongs on the module whose filter must run first (for example, the
Authentication module's OAuth bearer filter must run before the FHIR Proxy
filter, so Authentication declares awareness of FHIR Proxy, and FHIR Proxy's
own `requires Authentication` edge is removed).

Startup validation should be read-only, deterministic and bounded. Failure
must state the missing module, metadata or closure without secrets or patient
data. Emit one stable success marker with the source digest and relevant count.
Never catch an activation failure merely to keep the module shown as started.

## Source-to-release propagation

An SRX OMOD is complete only through this exact chain:

1. source module under `platform/`;
2. source-built platform reactor entry;
3. isolated `.m2-distro-repo` producer artifact;
4. Ozone distro dependency and final distro module bytes;
5. `deploy/application-component-lock.json` assembly classification;
6. release-planned OpenMRS image;
7. exact release manifest and OMOD checksum manifest;
8. default `build` deployment, or `deploy-release` for a compatible existing
   release, owning activation, module upgrade, conditional Created-service
   convergence, reconciliation and proxy restart; or the explicitly requested
   `build --build-only` inert stop;
9. exact runtime OMOD hash/count proof, module startup and functional readback.

For every source-built assembled OMOD, the existing application component
graph records its source root, production-input digest and exact module
version, and verifies that the distro consumes that same version. A production
input change must advance the module's numeric version before the generated
lock can be refreshed. Documentation-only and test-only changes do not require
a runtime version.

Preserve the imported upstream version as the base and append a downstream
numeric revision, for example upstream `1.0.1-SNAPSHOT` becomes
`1.0.1.0.1-SNAPSHOT`. Increment only the downstream tail for local changes;
when adopting a newer upstream, replace the base and restart the tail. Do not
use a qualifier-only local suffix: OpenMRS strips qualifiers before comparing
module versions, so it would not prove an upgrade. Keep the root version,
API/OMOD parent versions and distro dependency exact.

O3 reads the same version through the framework's `isVersionSatisfied`, which
keeps only the first three numeric parts and treats a qualifier as a semver
prerelease: `7.2.0.0.1` is evaluated as `7.2.0` and `2.2.0.0.11-SNAPSHOT` as
`2.2.0-SNAPSHOT`. A frontend range floor on a `-SNAPSHOT` module therefore
needs the `-0` prerelease floor (`>=2.2.0-0`), and a range ceiling must still
admit the downstream tail. `tools/application-component-graph.py check`
evaluates every assembled O3 module's `backendDependencies` and
`optionalBackendDependencies` against the assembled OMOD versions and fails on
any range that rejects them. OpenMRS itself compares every numeric part, so
`require_module` floors are proven by the runtime module-start readback, not
by this check.

Use only `deploy/srx-compose.sh` on the deployment host. The default `build` completes the
whole build-to-ready chain and returns zero only after runtime gates pass.
`build --build-only` is the sole inert release-forming path. Direct activation
is prohibited and manual `up -d` cannot establish readiness. Do not use host
`~/.m2` in place of `.m2-distro-repo`, a published same-version
OMOD in place of reactor output, or `deploy/distro` in place of the activated
release's `DISTRO_PATH`.

The component lock and IAM module-specialty contract must both include the
module. The former proves build/assembly ownership; the latter declares whether
the module contributes native authorization models or delegates entirely to
OpenMRS. O3 remains presentation-only.

## Advice, classloading and request behavior

Service advice is application behavior, not a convenient hook. Before adding
it, prove the one canonical service boundary and every ingress that reaches or
bypasses it. Document daemon/background semantics, transaction timing,
idempotency, audit and negative behavior. Advice must not compensate for a
missing native privilege or move domain logic out of its owner.

Keep shared OpenMRS and assembled-module dependencies `provided` where the
runtime owns them. Packaging a second incompatible copy can create classloader
failures that appear only at activation. Static class presence and unit tests
cannot prove runtime compatibility.

OpenMRS persistent entities must not cross an asynchronous context boundary.
An HTTP request and a `Daemon` task use distinct Hibernate sessions even when
they share the same service proxy. Carry immutable canonical identifiers such
as role names into the task, then resolve `User`, `Role` and other persistent
objects inside the daemon thread immediately before the service mutation. A
lazy collection such as `Role.inheritedRoles` retained from the request session
will otherwise fail with an illegal two-session association. Do not compensate
with direct SQL, detached copies, broader roles or Hibernate settings; prove
the exact identifier set, fail closed on a missing native object, and test that
the task uses entities resolved in its own context.

A servlet with its own `CustomDispatcherServlet` creates its own Spring child
context, separate from the module's root context; beans a pinned third-party
library wires through mutable `@Resource`/`@Autowired` field injection inside
that child context can fail to resolve even when the same bean type exists in
the parent, because field injection depends on the exact context that
instantiates the bean, not on type availability anywhere in the hierarchy. If
excluding the parent's `@Configuration` classes from the child's controller
scan looks like a duplicate-bean fix, verify against a live packaged release
before trusting it: it can silently remove the bean the child controller
actually needs, producing a runtime request failure (not a startup failure)
whose response can leak the removed bean's configuration. The durable fix is to
express the pinned library's beans explicitly in the child context using
required bean-method injection instead of relying on the library's own mutable
field injection, and to scope the servlet's registration/filter mapping to
exactly the endpoints it must own (for example, `OAuth2BeanFactory` inside
OpenMRS's OAuth servlet child context, wired through Spring Security OAuth
2.3.5).

## Required evidence

Every module change carries, in the same task:

- source-adjacent README and changelog;
- exact platform, dependency, module-ID and package compatibility;
- unit tests for the owned behavior and failure boundary;
- a static guard binding `config.xml`, reactor, distro, component lock and
  documentation;
- `testing/test-catalog.yaml` registration for every SRX-owned guard;
- deployment-host Maven/package evidence from the exact proposed source;
- exact component-lock module IDs plus final OMOD version/byte proof at the
  consumed distro and `/openmrs/data/modules` runtime paths;
- OpenMRS module REST/startup-log evidence;
- native database or API readback and a behavior-level positive/negative probe
  when the module changes request behavior.

For a read-only validator, runtime acceptance is the started module, matching
digest marker and exact native state; it must also prove absence of the behavior
or metadata it forbids. Never call container health or a loaded OMOD sufficient.

Some imported OpenMRS modules bind a source formatter into the Maven `test`
lifecycle. A focused deployment-host test must therefore begin and end with a clean source
checkout. If the lifecycle formats tracked files, inspect and carry that exact
formatter output through the normal source route, keep the existing candidate
inert, and rerun the test at the promoted source. A behaviorally equivalent but
byte-different candidate is not exact-tested evidence.

## Upgrade, rollback and diagnostics

Upgrade the module, its declarative inputs and validators in one exact release.
OpenMRS runs each module's unexecuted `liquibase.xml` changesets whenever that
module starts; Liquibase changeset identity owns replay independently of the
OMOD version. The numeric version advance protects Maven/Ozone artifact
propagation and native module replacement. It must never be used to rename,
rewrite or replay an already published changeset.
Rollback uses `deploy-release` for a compatible prior complete release. If a
module owns persistent migration state, document forward/backward compatibility
and the separate reviewed data action; never delete metadata during ordinary rollback.

Diagnose in this order: active release/source SHA, final OMOD byte identity,
OpenMRS module state, declared package dependencies and versions, startup log,
Initializer final rows, then native functional readback. Do not hand-edit the
database, weaken validation or change application behavior to obtain a green
startup.

The reusable deployment and packaging details remain in
`docs/architecture/build-release-and-provenance.md`,
`docs/operations/vps-build-release-deploy.md` and
`docs/operations/troubleshooting-gotchas.md`.
