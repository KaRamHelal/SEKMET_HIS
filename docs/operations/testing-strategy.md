# Project-wide testing strategy

## Evidence model

SEKMET HIS separates six verification layers. Passing an earlier layer does not
imply a later one passed.

| Level | Proves | Does not prove |
|---|---|---|
| T0 static/contract | Source graph, pins, paths, policy, and configuration invariants | Compilation or behavior |
| T1 unit/component | Owner-local behavior and test infrastructure | Final artifact or integration |
| T2 build/provenance | Dependency-correct artifacts from local source | Activation or runtime state |
| T3 runtime | Activated services, databases, routes, and stable processes | Business propagation |
| T4 end-to-end | Direct Chrome DevTools real browser journey and W1-W6 cross-surface behavior | Clean-clone reproducibility |
| T5 release acceptance | Full zero-cache or release reconstruction, complete functional verification, and immutable source/release/image pinning | Unrelated deferred test debt |

The machine-readable test lane catalogue is
[`testing/test-catalog.yaml`](../../testing/test-catalog.yaml). It records
execution prerequisites, mutation class, evidence markers, and acceptance scope.
Existing scripts remain the sole execution owners; the catalogue is not a
second runner. For complete CLI flags and environment variables, see
[Build & deployment flags reference](../BUILD_AND_DEPLOY_FLAGS.md).

## Execution model

- **T0 static CI (`python3 tools/run-static-ci.py`)** runs locally and in
  GitHub Actions (`.github/workflows/static-ci.yml`) with Python 3 and no
  Docker requirement.
- **T1–T3 build, test, and runtime suites** run on a Docker-enabled build or
  deployment host via `deploy/srx-compose.sh` and `tools/verify-*.sh`.
- **T4 browser verification** uses direct Chrome DevTools against a fresh,
  isolated system Chrome profile with real Keycloak login (never injecting
  cookies, tokens, or saved storage). Keep local browser profiles, traces, and
  screenshots outside the repository worktree.

Never substitute static checks for application builds, runtime convergence, or
live browser verification.

## Per-change sequence

1. Reproduce the failure through its real owner.
2. Classify it as test isolation/lifecycle/performance, production behavior,
   build/provenance, retained state, edge, or cross-system propagation.
3. Run the narrow owner test and family invariant.
4. Run affected consumers and downstream integration.
5. Group compatible same-class repairs into one candidate.
6. Form and activate a complete release only when runtime evidence is required.

Tests expose behavior; they do not define it. Automated browser tests
(Playwright) provide repeatable diagnostics, while direct Chrome DevTools
verification or the owning backend authority establishes final behavior. Test
mocks must follow real exports and lifecycle and must never introduce
production aliases.

Release builds default `SRX_FRONTEND_SKIP_TESTS=true` so inherited upstream
frontend test debt is tracked independently via the dedicated
`build-check frontend-tests` diagnostic target; production compilation,
assembly, provenance, and T3/T4 behavior remain mandatory.

## T0: static and contract checks

T0 covers workspace integrity, Docker image pins, component/source closure,
network-download classification, executable modes, optional-family selection,
seed structure, browser-route structure, cache lineage, secret authority, and
documentation/test-catalogue integrity.

```bash
python3 tools/run-static-ci.py
python3 tools/run-static-ci.py --only <check-id ...>
```

The runner executes all 51 declared checks sequentially (`continue-on-failure`)
and verifies both exit status `0` and each guardrail's declared evidence
marker. Imported upstream test trees are excluded from this aggregate.

## T1: unit and component tests

### Maven

Run the full Maven test qualification through the wrapper:

```bash
SRX_MAVEN_TEST_MODE=run bash deploy/srx-compose.sh build-check runtime-artifacts
```

The wrapper holds the build lock and runs the Docker-capable Maven toolchain
outside BuildKit in a disposable pinned container (mounting the detached
snapshot, host networking, cache-root Maven repository, and Docker socket for
OpenMRS EIP and Flink Testcontainers). OpenMRS EIP and Flink run first as two
independent keep-going phases; if both pass, the Orthanc-enabled root reactor
runs with Maven `-T 4` and fail-at-end (`--fail-at-end`), emitting
`MAVEN_QUALIFICATION_TEST_FAIL` for any surefire/failsafe failure and verifying
both `MAVEN_QUALIFICATION_SIBLING_CLEANUP=PASS` and
`MAVEN_QUALIFICATION_CLEANUP=PASS`.

While iterating on failures, scope to specific Maven projects with
`SRX_MAVEN_TEST_MODULES` (see
[Build, release and deployment](vps-build-release-deploy.md)), then run one
unscoped pass as the final verdict.

### Frontend

Frontend tests run independently from release image builds via:

```bash
bash deploy/srx-compose.sh build-check frontend-tests
```

This target runs the main Turbo graph, medical-supply Jest suite, and Angular
form-entry suite in its own image and exports per-gate logs and `summary.txt`
(exiting zero deliberately so BuildKit exports failure logs). Use
`SRX_FRONTEND_TEST_FILTER` to isolate a single workspace package.

### Application-native owners

Odoo, SENAITE, Superset, Keycloak helpers, and EIP routes retain their native
test runners. The three SEKMET Odoo addons (`srx_hospital_finance`,
`srx_hospital_claims`, `srx_l10n_eg_ereceipt`) verify internal Claim/Appeal
finalization without delivery events, deterministic ETA receipt preparation,
fail-closed transport, and retained-state migration.
`tools/check-hospital-finance-contract.py` ties their canonical fields and
states to the EIP, OpenMRS read façade, and O3 consumers.

### Optional static N+1 shape gate

Inspect the enrolled static query-shape bounds on an active release commit with:

```bash
bash tools/verify-nplus1-runtime.sh \
  --expected-source <active-source-sha> \
  --expected-release <active-release-id>
```

Despite the historical filename, this is a static AST/XML analyzer that reads
four files from the exact release commit without starting Docker, Odoo, or a
database. Its JSON report under `history/nplus1-static/` is advisory and never
called by `build`, `deploy-release`, or CI.

## T2: build and provenance

Use `build-check <unit...>` for affected source families when no candidate is
needed. Require:

- complete Maven fail-at-end reactor summary with no failed/skipped required
  modules;
- expected OMOD and O3 bundle closure;
- source owner to reactor output to final distro byte identity;
- no unclassified application source download;
- complete image receipts and dependency-correct reuse decisions.

A full `build` forms, activates, converges, and verifies one exact candidate;
`build --build-only` is the inert candidate boundary.

For a collective failure-inventory pass across build and deployment gates, run
`build --deployment-test` or `deploy-release --deployment-test <release-id>`.
Every selected BuildKit/Compose target finishes independently, deployment gates
continue across independent branches while marking unsafe descendants `BLOCKED`,
and an atomic TSV ledger is written to `SRX_DEPLOYMENT_TEST_LEDGER`. Any failed
or blocked required gate keeps the lifecycle failed and returns non-zero; only
an all-pass ledger reaches `ready`.

## T3: activated runtime

After `build` or `deploy-release` reports `ready`, verify:

- all supported services have valid running or exited-zero state;
- zero restart loops and stable restart counts;
- Keycloak, EIP, and Analytics databases/roles;
- active EIPs and their exact mounted route JARs;
- Kafka Connect connectors/tasks and all 15 Flink jobs in `RUNNING` state;
- Superset web, init, and worker;
- portal, OAuth, Clinical assets, and all 46 enabled O3 modules;
- DNS, TLS, and public edge rejection rules.

Health endpoints are necessary but not sufficient; inspect the owning service
state (such as Flink job states and connector tasks).

## T4: browser and cross-surface verification

Direct browser verification in a fresh, isolated system Chrome profile (using
real managed-profile login via Keycloak — never injecting tokens, cookies, or
storage) is the primary authority for public URLs, redirects, popups, network
responses, console errors, and rendered pages.

Playwright (`tools/verify-d20-transactions.sh` / `tools/run-ozone-e2e.sh`)
provides complementary, repeatable regression diagnostics and traces; update
the closest Playwright spec and shared helper whenever direct browser testing
uncovers a new regression class.

### Canonical matrix home and release use

Deployed-frontend acceptance matrices live under
[`testing/ozone-e2e/matrices/`](../../testing/ozone-e2e/matrices/). Its
[`README`](../../testing/ozone-e2e/README.md) defines naming, placement,
evidence, and evolution rules. When a change alters user-visible behavior,
update the closest matrix in the same change.

Matrices run in a clean Chrome profile against an already-deployed release.
Execute every independent row to produce one collective verdict without
stopping on the first failure.

### Canonical browser entry point

Every browser verification against deployed public SEKMET starts through the
W1 entry contract. Establish console, failed-response, and unexpected-external-
host observation before the first workflow action, then:

1. Start system Chrome in a fresh named isolated browser profile and open
   `https://sekmet.example.org/login` (using your configured portal hostname).
2. Keep English selected for the English W1-W6 locator contract, require the
   `Welcome to SEKMET` heading, and choose `Sign in securely`.
3. Require your configured identity host (`sekmet-auth.example.org`), realm
   `sekmet`, client `sekmet-clinical`, and SEKMET branding. Enter the real
   `sekmet-50` credentials normally; handle `Continue` when Keycloak presents
   it, then choose `Sign in`. Obtain credentials from the deployment
   environment without recording or printing them.
4. Require `https://<portal-hostname>/apps`, the `Choose your workspace`
   heading, and the authorized workspace launchers (Clinical, ERP, Laboratory,
   Radiology when enabled, and Analytics). This is the shared authenticated
   branch point.
5. A Clinical test chooses `SEKMET Clinical`, requires
   `<clinical-hostname>/login/location`, and opens the native picker explicitly
   when a retained preference would otherwise skip it. English selects
   `Inpatient Ward`; Arabic selects `جناح المرضى الداخليين`. Each branch
   requires the other language's label to be absent and clicks the visible
   Carbon label associated with the hidden radio input, matching real user
   interaction. It confirms the same location UUID and allows the native
   `/home` redirect to a child dashboard only after enabled `Search patient`,
   exact `Add patient`, `My Account`, and `App Menu` actions prove the shell is
   stable. Only after this readiness gate may it navigate to the O3 or
   authenticated administration route under test.

ERP, Laboratory, Radiology, and Analytics tests branch from `/apps` in the same
browser context; they do not authenticate directly at an application host. A
test specifically exercising an unauthenticated Clinical deep-link return may
start at that deep link, but must still complete the normal portal and Keycloak
flow and return to the requested validated Clinical path.

Direct Clinical login, REST-session creation, and cookie, token, local-storage,
or saved-storage-state injection are not browser-acceptance evidence. For
diagnostic Playwright Clinical journeys, reuse the existing
[`OpenMRS.login()` helper](../../testing/ozone-e2e/e2e/utils/functions/openmrs.ts)
with `O3_FACADE_URL` configured. The
[`sekmet-branded-milestone` specification](../../testing/ozone-e2e/e2e/tests/sekmet-branded-milestone.spec.ts)
remains the repeatable W1 launcher assertion owner.

The Arabic W1 matrix branch starts a fresh context at shared `/login`, selects
Arabic there, requires native Arabic and RTL in Keycloak, then opens Clinical,
ERP, Laboratory, and Analytics from the Arabic launcher. Each destination must
expose an Arabic document locale, RTL direction, no gateway error, and no
request to an external host. Clinical must render the native Arabic Location
value on its first authenticated selection screen, exclude the canonical
English display, select that same UUID, and reach `/home`. The branch returns
to the shared launcher, performs coordinated global logout, selects English on
the next `/login`, and requires LTR English before ending.

Location administration verification opens the LegacyUI Location form in a
fresh authenticated Arabic session and confirms the native field label
`اسم الموقع بالعربية` (`Arabic location name` in English), `lang=ar`, RTL
direction, and translated page chrome without raw message codes, and confirms
that submitting a missing required Arabic value is rejected without persisting
a partial Location.

The canonical definitions and executable-owner mapping for the six cross-surface
workflow families (W1–W6) are maintained in
[`w1-w6-cross-surface-release-acceptance.md`](../../testing/ozone-e2e/matrices/w1-w6-cross-surface-release-acceptance.md).
Hospital-finance browser verification is maintained in
[`odoo-finance-inventory-release-acceptance.md`](../../testing/ozone-e2e/matrices/odoo-finance-inventory-release-acceptance.md),
including finalizing one internal claim, preparing/downloading one ETA receipt
payload, and proving neither contacts an external host.

Use unique run markers and source identifiers. Wait for the owning asynchronous
boundary rather than arbitrary sleeps, and re-read correlated downstream state
after queues settle.

## Dependency-complete release campaigns

When grouping dependent changes into one release, qualify all existing test
definitions and prerequisites before forming the candidate. Build and activate
one exact dependency-complete revision rather than deploying partial
subsections. Run prerequisite foundations first, continue independent safe
checks after a failure, mark only genuinely unsafe dependents `BLOCKED`, and
classify all safe failures together before correcting source.

## T5: release acceptance

Release acceptance builds or reuses one complete candidate from clean `main`,
requires the lifecycle to reach `ready` in the canonical `ozone-docker-compose`
deployment, passes runtime and T4 browser matrices in direct Chrome DevTools,
and records exact source, release, and immutable image digests.

## Accounts and data mutation

- `sekmet-50` (`hospital-admin`) owns ordinary hospital acceptance journeys and
  must lack developer/deployer privileges.
- `sekmettest` (`golden-test`) retains maximum-role technical diagnostics and
  must not replace the ordinary `sekmet-50` hospital acceptance journey.
- Release acceptance requires
  `bash tools/verify-sekmet-access-profiles.sh --scope live` after fresh
  application logins, matching the
  [native access ledger](../architecture/sekmet-managed-access-profiles.md).
- The release lifecycle reconciles every enabled module and retained owner,
  including both managed profiles, on every `build` and `deploy-release`.
  Patient/demo data seeding remains a separate manual operation.
- Browser tests may create uniquely marked disposable business data; database
  deletion/reset remains a separately confirmed maintenance action.
