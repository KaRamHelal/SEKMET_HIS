# Project-wide testing strategy

## Evidence model

SRX HIS separates six evidence layers. Passing an earlier layer does not imply
a later one passed.

| Level | Proves | Does not prove |
|---|---|---|
| T0 static/contract | Source graph, pins, paths, policy and configuration invariants | Compilation or behavior |
| T1 unit/component | Owner-local behavior and test infrastructure | Final artifact or integration |
| T2 build/provenance | Dependency-correct artifacts from local source | Activation or runtime state |
| T3 runtime | Activated services, databases, routes and stable processes | Business propagation |
| T4 milestone | Direct Chrome DevTools real browser journey and W1-W6 cross-surface behavior | Clean-clone golden reproducibility |
| T5 golden beta | Direct live zero-project-cache reconstruction, complete current-functionality verification and immutable source/release/image pinning | Deferred unrelated test debt or future capability |

The machine-readable supported lane catalogue is
[`testing/test-catalog.yaml`](../../testing/test-catalog.yaml). It records
execution authority, prerequisites, mutation class, evidence and whether a
lane blocks milestone or golden acceptance. Existing scripts remain the sole
execution owners; the catalogue is not a second runner.

## Execution authority

All source tests, Docker builds, Maven/frontend runs, reconciliation and backend
verification execute on the build/deployment host. Direct Chrome DevTools
verification against an installed system Chrome browser is the authority for deployed
public SEKMET browser verification. Local profiles, traces and screenshots stay
outside the worktree. Do not install another browser or Playwright copy in the
repository.

The sole source-test exception is the manifest-bound T0 static aggregate below,
which produces the exact-SHA local publication receipt without building or
contacting runtime state. If that local runner is missing, broken or
incompatible, repair only its approved receipt environment or stop and report
the publication blocker. Never replace it with an ad-hoc local container,
frontend test, component test, application build or runtime verification; all
such evidence remains VPS-owned.

Operators may explicitly relocate one named static run for
one exact candidate when needed. Treat it as a bounded exception rather than a new default:
use an isolated checkout, record the host, reason, exact SHA and complete
unmodified results, keep the canonical source checkout clean and do not extend
the exception to application builds, later candidates or unrelated gates.

## Per-change sequence

1. Reproduce the failure through its real owner.
2. Classify it as test isolation/lifecycle/performance, production behavior,
   build/provenance, retained state, edge or cross-system propagation.
3. Run the narrow owner test and family invariant.
4. Run affected consumers and downstream integration.
5. Fold all known compatible same-class repairs into one candidate.
6. Form and activate a complete release only when runtime evidence is required.

Tests may expose behavior; they do not define it. An automated-browser result
is diagnostic until direct Chrome DevTools browser verification or the owning non-browser authority
reproduces the claimed behavior. Test mocks must follow real exports and
lifecycle and cannot change runtime code or dependency selection.

Golden production candidates separate inherited comprehensive frontend test
debt from release formation. The deployment wrapper defaults
`SRX_FRONTEND_SKIP_TESTS=true`; independent test evidence comes from the
`frontend-tests` target. Explicit `false` exists only to diagnose the legacy
coupled path and is not part of ordinary candidate formation. Unrelated
test-debt recovery remains deferred to HIS-0006; production compilation,
assembly, provenance and T3/T4 behavior remain mandatory.

## T0: static and contract checks

This layer covers workspace integrity, Docker pins, component/source closure,
network-download classification, executable modes, optional-family selection,
seed structure, browser-route structure, cache lineage and documentation/test
catalogue integrity. Shell and Python fixtures for deployment helpers also run
here when they do not require live services.

Run the static verification aggregate locally with Python 3 (no Docker required):

```bash
python3 tools/run-static-ci.py
```

Pass `--only <check-id ...>` to run a focused subset.

`testing/test-catalog.yaml` binds every current contract to one or more
SEKMET-owned static guardrails and classifies non-static runtime checks
separately. The runner executes all 51 checks sequentially (`continue-on-failure`)
and verifies both exit status `0` and each guardrail's declared evidence marker.
Imported and forked test trees are excluded from this aggregate. GitHub Actions
(`.github/workflows/static-ci.yml`) runs the exact same `python3 tools/run-static-ci.py`
suite on every push and pull request targeting `main`.

T0 is fast diagnosis. It cannot certify that an OMOD loaded, an image contains
the intended bytes or a route behaves in a browser.

## T1: unit and component tests

### Maven

Run application tests through the existing catalogued command:

```bash
SRX_MAVEN_TEST_MODE=run bash deploy/srx-compose.sh build-check runtime-artifacts
```

The wrapper retains the exact detached source and build lock but runs the test
mode outside BuildKit in one disposable pinned Maven/Java toolchain container.
It mounts the same absolute snapshot path, host networking, a cache-root Maven
repository and the Docker socket so the unmodified OpenMRS EIP and Ozone Flink
Testcontainers owners can create sibling containers. The Docker socket is
never passed to BuildKit, and normal artifact packaging stays there with tests
skipped only through `-DskipTests`.

OpenMRS EIP and Flink run first as two complete keep-going phases; preserve and
report both results. The root reactor is `BLOCKED` if either fails. Otherwise
one complete Orthanc-enabled root reactor runs. Every phase uses Maven T4 and
native fail-at-end. Test isolation, fixed-port or shared-state defects are
repaired in the owning test infrastructure rather than hidden by a serial
reactor. Require removal of the disposable toolchain, no newly retained test
container, conditional cleanup of a test-created empty `web` network and a
clean exact-source snapshot. Require both
`MAVEN_QUALIFICATION_SIBLING_CLEANUP=PASS` and
`MAVEN_QUALIFICATION_CLEANUP=PASS`; the former owns Testcontainers/network
cleanup and the latter owns the toolchain container/image. Packaging must
still compile tests and publish attached test JARs.

While fixing failures, set `SRX_MAVEN_TEST_MODULES` to a comma-separated Maven
project list to test only those projects on current `main` (see
`docs/operations/vps-build-release-deploy.md`). Use one unscoped run as the
final verdict, not as the diagnosis loop.

### Frontend

Frontend tests execute independently from production release builds through:

```bash
bash deploy/srx-compose.sh build-check frontend-tests
```

That diagnostic target runs the main Turbo graph, medical-supply Jest suite
and Angular form-entry suite in its own image and exports per-gate logs. Read
its `summary.txt`; the runner exits zero deliberately so BuildKit can export
failed-test evidence. Use `SRX_FRONTEND_TEST_FILTER` only for one isolated
non-aggregate package.

While HIS-0006's known failures remain open, production builds use the
wrapper's `SRX_FRONTEND_SKIP_TESTS=true` default and never execute this runner
as part of an application image. HIS-0006 owns causal batches and eventual
green recovery. After recovery, changing the release/test relationship
requires its own recorded decision; do not silently recouple tests to candidate
formation.

Never fix a missing mock export by adding a production alias. Restore browser
spies/lifecycle after every test. Performance assertions must run under bounded
workers before production is blamed.

### Application-native owners

Odoo, SENAITE, Superset, Keycloak helpers and EIP routes retain their native
test runners. Imported dormant-component suites do not become default-release
gates merely because their source exists; applicability follows the active
build/runtime contract.

The three SRX Odoo addons are active owners. Their focused tests must prove
internal Claim/Appeal finalization without delivery events, deterministic ETA
receipt preparation, fail-closed transport and retained-state migration. The
hospital-finance contract check then ties their canonical fields and states to
the EIP, OpenMRS read façade and O3 consumer; it does not replace those
behavioral tests.

### Optional static N+1 shape gate

N+1 suspicion is not a default test or release gate. On the VPS, an operator
may explicitly inspect the exact active release source with:

```bash
bash tools/verify-nplus1-runtime.sh \
  --expected-source <active-source-sha> \
  --expected-release <active-release-id>
```

Despite the retained historical filename, this is a static source gate. It
extracts four files from the exact release commit, parses Python AST and Odoo
view XML, and never imports or executes application code. It does not start
Docker or Odoo, open a database, or make RPC, HTTP or other network calls.

Every enrolled scenario has an owning business use case and a declared maximum
call-site coefficient. Authority effective-role reads allow one fixed Admin
call plus one client-loop call; role assignment allows three client-loop calls
plus one nested role-loop call. Odoo enrollment preserves the intended form
workflows: draft refund constraints may perform one lookup per edited line;
refund submission may lock once per request and query once per distinct invoice
line; and requisition requester/operator checks may perform two location
hierarchy queries per requisition, independent of product-line count. The XML
inspection records those actions' surfaces and the editable-line context as
informational use-case evidence; UI structure alone cannot fail the gate. Lower
call-site coefficients pass.

The JSON report under `history/nplus1-static/` is advisory and records every
excluded or ambiguous owner as `notEvaluated`. In particular, synthetic
multi-record calls to private Odoo helpers do not establish a business-use-case
N+1 defect. A non-zero `REVIEW` proves only that a narrowly enrolled static
shape grew beyond its declared use-case shape. It does not prove a query bug.
The command is deliberately outside the normal static aggregate and ordinary
application suites, is never called by `build`, `deploy-release`, promotion,
RC3 or Golden, and cannot alter release eligibility. Any production correction
still requires a separate exact-use-case reproduction, behavior-equivalence
proof and explicit authorization.

## T2: build and provenance

Use `build-check` for affected source families when no candidate is needed.
Require:

- complete Maven fail-at-end reactor summary with no failed/skipped required
  modules; after a failure, unaffected modules must still run while only true
  dependents are skipped and the aggregate remains non-zero;
- expected OMOD and O3 bundle closure;
- source owner to reactor output to final distro byte identity;
- no unclassified application source download;
- complete image receipts and dependency-correct reuse decisions.

A full `build` forms, activates, converges and proves one exact candidate;
`build --build-only` is the sole inert boundary. Hidden or unrecorded
test-skipping invalidates evidence. The input-digested
`SRX_FRONTEND_SKIP_TESTS=true` production default is the recorded policy;
independent frontend-test receipts remain diagnostic while deployed behavior
remains required evidence.

For a production-shaped collective campaign, use `build --deployment-test`.
It waits for every submitted build/cache target, then runs the ordinary serial
deployment graph while continuing independent gates and marking unsafe
descendants with their first failed prerequisite. `deploy-release
--deployment-test <release-id>` applies the same collection to a D141-or-newer
exact candidate. D20 completes all independent readback sections and blocks
only its restart observation when the baseline service inventory is invalid.
The private deployment-test ledger creation does not leak its process umask to
release artifacts. The held SENAITE pair is started and completes its existing
current-state convergence before release-status, provenance and D20 inspect it;
an unrelated O3 readback failure cannot prevent that server-side start.
Any failed or blocked required gate keeps the lifecycle failed and returns
nonzero; only an all-pass ledger may write `ready`. Classify the complete TSV
ledger before changing source or starting another deployment.

## T3: activated runtime

After `build` or `deploy-release` reports `ready`, verify:

- all supported services have valid running or exited-zero state;
- zero restart loops and stable restart counts;
- Keycloak, EIP and Analytics databases/roles;
- both active EIPs and their exact mounted route JARs;
- connectors/tasks and every declared Flink job;
- Superset web, init and worker;
- portal/OAuth/Clinical assets and every enabled O3 module;
- DNS, TLS and public edge rejection rules.

Health endpoints are necessary but not sufficient. Runtime checks must inspect
the state relevant to the service, such as Flink job state and connector tasks.

## T4: milestone browser and propagation

Direct browser verification in a fresh, isolated system Chrome profile (using
real managed-profile login via Keycloak — never injecting tokens, cookies, or
storage) is the primary authority for public URLs, redirects, popups, network
responses, console errors, and rendered pages.

Playwright (`tools/verify-d20-transactions.sh` / `tools/run-ozone-e2e.sh`)
provides complementary, repeatable regression diagnostics and traces; findings
from direct browser verification should be reflected by updating or
strengthening the closest Playwright specification and shared helper.

### Canonical matrix home and release use

Every current deployed-frontend release acceptance matrix lives under
[`testing/ozone-e2e/matrices/`](../../testing/ozone-e2e/matrices/). Its
[`README`](../../testing/ozone-e2e/README.md) defines naming, placement,
evidence, and evolution rules. The matrix index and
[`testing/test-catalog.yaml`](../../testing/test-catalog.yaml) together identify
the current supported set and its executable owners.

When ongoing work adds or changes user-visible behavior, update the closest
matrix in the same change. Imported component tests stay beside their
`frontend-o3/**` source, while backend/EIP/database verifiers stay with their
non-browser owner and are linked as supporting evidence.

These matrices run in a clean Chrome profile against an exact already-built
deployment. They are not inserted into the release-forming build command, and
every independent row should be executed to produce one collective verdict
without stopping on the first failure. A new source or release invalidates the
prior acceptance result.

On the VPS, `tools/verify-d20-transactions.sh` remains an optional diagnostic
Playwright owner. It resolves the selected deployment's public and internal
URLs and canonical runtime credentials, then delegates either its default flow
set or supplied focused spec filenames to `tools/run-ozone-e2e.sh`. The latter
remains a generic pinned-runtime runner. Neither command blocks milestone or
Golden acceptance, and neither may convert a fixture, locator, timeout or
helper assumption into a product defect. Specialized milestone and customer-
demo wrappers have the same diagnostic status.

### Canonical browser entry point

The operations runbook is the complete execution authority. Every browser
verification against deployed public SEKMET starts through the existing W1
entry contract. Establish console, failed-response and unexpected-external-
host observation before the first workflow action, then:

1. Start system Chrome in a fresh named isolated browser profile and open
   `https://sekmet.example.org/login` (using your configured portal hostname).
2. Keep English selected for the current W1-W6 locator contract, require the
   `Welcome to SEKMET` heading and choose `Sign in securely`.
3. Require `sekmet-auth.example.org`, realm `sekmet`, client
   `sekmet-clinical` and SEKMET branding. Enter the real `sekmet-50`
   credentials normally; handle `Continue` when Keycloak presents it, then
   choose `Sign in`. Obtain credentials from the deployment environment
   without recording or printing them.
4. Require `https://sekmet.example.org/apps`, the
   `Choose your workspace` heading and the Clinical, ERP, Laboratory and
   Analytics launchers. This is the shared authenticated branch point.
5. A Clinical test chooses `SEKMET Clinical`, requires
   `sekmet-clinical.example.org/login/location`, and opens the native picker
   explicitly when a retained preference would otherwise skip it. English
   selects `Inpatient Ward`; Arabic selects `جناح المرضى الداخليين`. Each
   branch requires the other language's label to be absent and clicks the
   visible Carbon label associated with the hidden radio input, matching real
   user interaction. It confirms the same location UUID and allows the native
   `/home` redirect to a child dashboard only after enabled `Search patient`,
   exact `Add patient`, `My Account` and `App Menu` actions prove the shell is
   stable. Only after this readiness gate may it navigate to the O3 or
   authenticated administration route under test.

ERP, Laboratory and Analytics tests branch from `/apps` in the same browser
context; they do not authenticate directly at an application host. A test
whose explicit subject is an unauthenticated Clinical deep-link return may
start at that deep link, but it must still complete the normal portal and
Keycloak flow and return to the requested validated Clinical path.

Direct Clinical login, REST-session creation and cookie, token, local-storage
or saved-storage-state injection are not browser-acceptance evidence. For
diagnostic Playwright Clinical journeys, reuse the existing
[`OpenMRS.login()` helper](../../testing/ozone-e2e/e2e/utils/functions/openmrs.ts)
with `O3_FACADE_URL` configured; do not copy its portal, identity, launcher or
location selectors into another helper. The
[`sekmet-branded-milestone` specification](../../testing/ozone-e2e/e2e/tests/sekmet-branded-milestone.spec.ts)
remains the repeatable W1 four-launcher assertion owner.

The Arabic W1 matrix branch starts a fresh runbook context at shared `/login`,
selects Arabic there, requires native Arabic and RTL in Keycloak, then opens
Clinical, ERP, Laboratory and Analytics from the Arabic launcher. Each
destination must expose an Arabic document locale, RTL direction, no gateway
error and no request to an external host. Clinical must additionally render
the native Arabic Location value on its first authenticated selection screen,
exclude the canonical English display, select that same UUID and reach
`/home`. The branch returns to the shared launcher, performs coordinated global
logout, selects English on the next `/login` and requires LTR English before
ending. The existing specification may probe this behavior diagnostically; it
does not own the verdict.

Location administration acceptance additionally opens the existing LegacyUI
Location form in a fresh authenticated Arabic session and visually requires
the native field label `اسم الموقع بالعربية`; the matching English session
requires `Arabic location name`. Arabic must also expose `lang=ar`, RTL
direction and translated page chrome without raw message codes; English must
resolve the same native keys normally. The same form must reject a missing
required Arabic value without persisting a partial Location. The static Arabic
guard binds the one Initializer `Display:en`/`Display:ar` owner, the preserved
OpenMRS parent message source, both LegacyUI document shells and the generic
native-message lookup, but does not replace this visual and validation check.

The canonical definitions and executable-owner mapping for the six workflow
families are maintained in
[`w1-w6-cross-surface-release-acceptance.md`](../../testing/ozone-e2e/matrices/w1-w6-cross-surface-release-acceptance.md).
W1-W6 remain the numbered cross-surface families. New application-wide browser
matrices use their own stable scope prefix rather than inventing W7.

Hospital-finance acceptance additionally opens the native Odoo Hospital Finance
menus as `sekmet-50`, finalizes one internal claim, prepares/downloads one ETA
receipt payload and proves that neither action contacts an external host. Its
complete maintained surface is
[`odoo-finance-inventory-release-acceptance.md`](../../testing/ozone-e2e/matrices/odoo-finance-inventory-release-acceptance.md).
This extends ERP acceptance without adding a seventh cross-system workflow
family.

Use unique run markers and source identifiers. Wait for the owning asynchronous
boundary rather than arbitrary sleeps. Re-read correlated downstream state
after queues settle.

## Dependency-complete release campaigns

When an active plan groups dependent source into one release campaign, qualify
all existing test definitions and prerequisites before forming the candidate.
Build and activate one exact dependency-complete `main` revision; do not form a
candidate per subsection or speculative fix. Run prerequisite foundations
first, then let every independent safe owner continue after a failure. Mark
only genuinely unsafe dependents `BLOCKED`, with the failed prerequisite and no
fabricated verdict. Collect and classify all safe failures before changing
source so corrections address a complete upstream-informed failure class.

HIS-0020 D99 applies this method to R2. The bounded correction classes recorded
by the 2026-09-13 completeness audit and their collective source qualification
must finish before release formation. One normal release-forming build then
owns the sole candidate. R1 foundation evidence runs first on that same release,
followed by every applicable R2 native, boundary/propagation and browser owner.
The campaign composes the existing test-catalog commands and matrices; it does
not create a runner, suite or release mode. A correction, including LAB-05B
after SENAITE replacement proof, receives one corrected complete R2 release,
never a LAB-, imaging- or finance-only deployment.

## T5: golden acceptance

Golden acceptance freezes the exact clean accepted `main`, forms or validly
reuses one complete cache-backed default candidate and requires the lifecycle
to reach `ready` in the single canonical live deployment before data or
behavior testing. It does not form a parallel candidate or deployment. A
source advance never starts another build automatically.

The deployment must finish with the applicable managed Egyptian configuration
and pass the complete runtime and catalogue-applicable T4 frontend matrices
through direct Chrome DevTools verification before immutable pinning. The versioned Golden
receipt and evidence tag bind
the exact application source, release and immutable image digests. Broad
component-test debt recovery remains a separate diagnostic lane and cannot
substitute for deployed frontend acceptance. Optional-family applicability is
defined by the active plan and test catalogue rather than inherited historical
defaults.

## Accounts and data mutation

- `sekmet-50` owns customer/milestone journeys and must lack developer/deployer
  privileges.
- `sekmettest` retains maximum-role technical diagnostics but cannot replace
  the ordinary `sekmet-50` beta acceptance journey.
- Golden acceptance also requires
  `bash tools/verify-sekmet-access-profiles.sh --scope live` after fresh
  application logins. Its sanitized receipt must match the exhaustive [native access
  ledger](../architecture/sekmet-managed-access-profiles.md).
- Golden is the explicit acceptance of that exact live release, not a second
  runtime; no separate parallel project or state root is part of the gate.
- The release lifecycle reconciles every enabled module and retained owner,
  including both protected accounts, on every release-forming build and every
  existing-release deployment. Patient/demo data remains separate and runs
  only when its managed inputs changed or an isolated test requires it; do not
  reseed patient data on every deployment.
- Browser/customer tests may create uniquely marked disposable business data.
  Database deletion/reset remains separately authorized destructive work.
