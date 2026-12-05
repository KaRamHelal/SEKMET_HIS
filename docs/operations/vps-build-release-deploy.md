# VPS build, release and deployment

## Execution environment

All project builds, Compose operations, tests, reconciliation and backend
verification run on the VPS:

```bash
ssh <deployment-host>
cd /opt/srx-his
```

Use the configured dedicated key and strict known-host verification. Do not
fall back to local Docker, Maven or frontend builds when SSH is unavailable.
Large GitHub or GHCR uploads also originate from the VPS; the development
machine's connection is not a supported publication path.

[`deploy/srx-compose.sh`](../../deploy/srx-compose.sh) is the sole Compose and
build wrapper. Never call `docker compose` directly; the wrapper owns file
selection, environment precedence, optional profiles, build contexts, release
planning and active-release resolution.

## Before a build

Use the [architecture explorer and guide](../architecture/system-overview.md#architecture-graph)
to trace changed source through its assemblies, build consumers and declared
service/store relationships. Its declaration graph is a review aid; the
rendered wrapper configuration and exact release receipts below establish the
effective topology. Graph changes follow the
development regeneration procedure.

1. Confirm the primary VPS worktree is clean and at the intended revision.
2. Inspect `bash deploy/srx-compose.sh release-status` to identify the actual
   active release and component origins.
3. Run `bash deploy/srx-compose.sh config` to validate the supported render.
4. Confirm sufficient disk headroom with `bash tools/srx-gc.sh preflight`.
5. Do not remove a live build lock. Identify its holder and wait unless an
   operator explicitly authorizes manual lock intervention.

Builds run from a detached immutable worktree. This lets the primary worktree
receive pushes without changing files beneath a running BuildKit graph. The
wrapper and exact-SHA VPS source sync share
`/opt/srx-his-state/source-sync.lock`. The wrapper holds it through bounded Git
worktree cleanup, clean-source capture, detached worktree creation and the
application-component graph check executed from that snapshot. It then releases
the lock and retains the same snapshot through default deployment readiness.
Primary HEAD movement after capture cannot change, cancel or invalidate the
invocation. The wrapper never switches source or implicitly starts another
build; a newer revision requires its own explicit build.

The detached source owner is the single persistent
`<SRX_BUILD_WORKTREES>/.snapshot` worktree. The build and source locks ensure it
has only one writer. Every build refuses a dirty or unregistered snapshot,
switches that clean worktree to the captured commit, validates it before use and
checks again before activation and after readiness. This avoids checking out
the repository's full tracked tree for every release without making the moving
primary checkout a build input.

## Candidate formation

```bash
bash deploy/srx-compose.sh build
```

This is the normal development release command. Zero means the exact candidate
was activated and PostgreSQL was health-gated. The complete effective Odoo addon
set was upgraded only if its exact backed-up input receipt differed or was
absent; that path fenced the OpenMRS-to-Odoo EIP. On every lifecycle, the one
native registry shell read back the selected modules, clinical-request RPC,
doctor-fee RPC and bed-occupancy RPC before that exact-release EIP was permitted
to start. Conditional Compose convergence completed, retained
D20/SENAITE/identity/Authority organization state and both protected profiles
were reconciled, the proxy was restarted and strict release, provenance,
OpenMRS, D20 and O3 readiness passed.

All release-owned native Odoo shell readbacks resolve `ODOO_DATABASE` once in
their shared runner from the same ordered Compose inputs: Ozone `.env`,
`deploy/golden.env`, then the OpenBao materialization, with later non-empty
values taking precedence. An absent value fails the release; callers must not
expand an assumed host-shell variable or bypass the shared runner.

When the Odoo reconciliation fingerprint changes, the same fenced gate upgrades
the selected addon set through the existing image entrypoint. That entrypoint
renders the mounted CSVs, and the image's existing patched module loader invokes
the checksum-bounded `odoo_initializer` startup hook exactly once after registry
load. The gate then reads back the canonical Keycloak authorization and logout
endpoints. A second shell invocation of the hook is prohibited because the
add-on registry singleton belongs to its first registry lifecycle; manual SQL
correction is not release evidence.

The entrypoint passes `-i` only for listed addons the database has not
installed; `-i` on an installed module re-initializes it and reloads its
`noupdate` data, which reset the seeded company, currencies and settings on
every Odoo start (HIS-0020 D222). Because an upgrade still overwrites what the
`setting`, `company`, `currency` and `partner` Initializer files set, the gate
removes their checksums with the receipt write, so the next Odoo start
reapplies them. The lifecycle's `odoo-setup-readback` then requires the
company in active EGP, the disabled OdooBot default and the inactive publisher
cron.

Use the sole explicit inert boundary only when the authorized workflow must
inspect or transfer a candidate before activation:

```bash
bash deploy/srx-compose.sh build --build-only
```

### First start on an empty application state

After the golden reset, or on a new server, form and deploy with:

```bash
bash deploy/srx-compose.sh build --cold
```

A first OpenMRS start seeds the OCL bundle, the concept CSVs and the drug
catalogue for about two hours while logging almost nothing. `--cold` carries
every accommodation that needs and nothing else changes (HIS-0020 D210): the
OpenMRS initialization wait allows four hours and also counts growth of the
OCL-item, concept and drug rows; the held EIPs are left out of Compose
convergence until `openmrs-readiness` passes; and that gate restarts OpenMRS
once when the first start could not register the OAuth2 login servlet. The
wrapper checks the application state (the Compose project's volumes, as the
golden reset defines it) before any build work: `--cold` on a live system and a
plain `build` on an empty state both stop at once. `--cold` cannot be combined
with `--build-only`.

To test the build rather than the content load, add `--skip-content` (HIS-0020
D215):

```bash
bash deploy/srx-compose.sh build --cold --skip-content
bash deploy/srx-compose.sh build --skip-content
```

It skips the OCL bundle (Initializer domain `ocl`: CIEL and the reference
collections) and the Egyptian drug catalogue (`concepts-egyptian-drugs*` and
`drugs-egyptian*` in OpenMRS, `product_variant/egyptian_drugs.csv` in Odoo),
through Initializer's native `initializer.domains` and
`initializer.exclude.<domain>` properties and the Odoo initializer's
`initializer_exclude_files`. OpenMRS Initializer then runs in
`continue_on_error`: content that refers to a skipped concept is reported, not
fatal, and the initialization wait tolerates Initializer CSV error summaries but
still fails on any module start error. Every other gate is unchanged. The
release records `developmentMode: skip-content` and `acceptanceEligible: false`,
so it is never RC3 or Golden evidence. The skipped files record no checksum, so
the next normal `build` on the same data loads them. The flag follows `build`
and `--cold` in that order and cannot be combined with `--build-only`.

A scoped request such as `build frontend` still includes every changed build
unit and affected downstream consumer. `build-check` performs diagnostic or
scoped verification without writing an activatable candidate.
A scoped release-forming `build` remains dependency-complete and follows the
same default deployment lifecycle.

The normal RC3 build includes Orthanc, its authorization service and the
existing OpenMRS/Orthanc EIP boundary:

```bash
bash deploy/srx-compose.sh build
```

`ENABLE_ORTHANC=false` is a supported deployment selection. It omits the PACS
build units, services, reconciliation and readiness gates and must still reach
`ready`; the resulting release cannot become the RC3 or Golden acceptance
candidate.

### Collective deployment-test lane

Use the same exact release lifecycle in collective mode when a campaign must
expose the complete build and convergence failure set in one pass:

```bash
bash deploy/srx-compose.sh build --deployment-test
bash deploy/srx-compose.sh deploy-release --deployment-test <release-id>
```

Selected and cache-only build targets finish independently. Deployment remains
serial: a gate runs only after its prerequisites pass, unsafe descendants
report their root blocker, and unrelated application branches continue. The
D20 runtime owner likewise completes its independent database, route, edge,
content and stability sections. Backup-scheduler resume is always attempted.

The command remains fail closed at the verdict: one failure or blocked required
gate prevents `ready` and returns nonzero. If all gates pass, the candidate is
the ordinary acceptance-eligible exact release. The atomic ledger path is
printed as `SRX_DEPLOYMENT_TEST_LEDGER` and lives under the existing state-root
`history/` directory. Logs carry command detail; the ledger contains no secrets
or patient data. Its private `umask 077` is scoped to ledger creation and does
not change permissions of later release artifacts. The flag cannot be combined
with `--build-only` and never changes Orthanc selection or retries with another
topology.

### Complete Maven qualification diagnostic

From a clean VPS `main`, run the one T1 catalogue owner:

```bash
SRX_MAVEN_TEST_MODE=run bash deploy/srx-compose.sh build-check runtime-artifacts
```

The scheduler acquires the normal build and source-sync locks, creates or
reuses the exact detached snapshot and then runs the Docker-capable Maven
toolchain outside BuildKit. Do not invoke its Dockerfile stage or Maven command
directly. Release packaging remains a separate BuildKit path and this command
creates neither a candidate nor an application deployment.

Read the terminal markers in dependency order:

1. `MAVEN_QUALIFICATION_PHASE` reports `openmrs-eip` and `flink-jobs`
   independently, even when the first one fails.
2. `root-reactor` is `BLOCKED` if either focused Docker owner fails; otherwise
   it reports the complete Orthanc-enabled fail-at-end reactor build, minus the
   OpenMRS EIP and Flink projects, which their own phases already built, tested
   and installed (`MAVEN_QUALIFICATION_ROOT_EXCLUDES`). Every
   module is tested even when a dependency's tests fail; `root-reactor-tests`
   then lists each failing class, from surefire and failsafe (`*IT`) reports,
   as `MAVEN_QUALIFICATION_TEST_FAIL class=…`
   and fails the qualification. Failed tests are not finalized into the Maven
   cache lineage, so they run again next time.
3. Existing OMOD and distro provenance run only after the root reactor passes.
4. `MAVEN_QUALIFICATION_SIBLING_CLEANUP=PASS` proves no new test container
   remains and removes `web` only when this invocation created it and it is
   empty.
5. `MAVEN_QUALIFICATION_CLEANUP=PASS` proves the disposable Maven container and
   its diagnostic image tag are absent.
6. `MAVEN_QUALIFICATION_SOURCE=PASS` binds the clean snapshot to the exact
   source revision. The qualification keeps its generated files out of the
   snapshot; a `FAIL mutated-snapshot` is a defect to fix, never a file to
   delete by hand before the next build.

Test JVMs receive exactly the JDK module opens that the production OpenMRS
Tomcat's `catalina.sh` sets; widen them only when production does.

To iterate on failing modules, scope the same command to Maven projects:

```bash
SRX_MAVEN_TEST_MODULES=:serialization.xstream-api,:addresshierarchy-api \
  SRX_MAVEN_TEST_MODE=run bash deploy/srx-compose.sh build-check runtime-artifacts
```

It takes the same locks, moves the same snapshot to current `main` and uses the
same toolchain and opens. The selected projects' dependencies are built without
tests (`-am -DskipTests`), then only the selected projects run their tests,
reported as `MAVEN_QUALIFICATION_SCOPE=modules`, `owner=scoped-tests` and the
usual `MAVEN_QUALIFICATION_TEST_FAIL` lines. A scoped run skips the EIP and
Flink phases, OMOD/distro provenance and lineage finalization. It is a
diagnostic only: the unscoped command remains the qualification verdict.

The toolchain uses host networking and binds the snapshot at the same absolute
path on both sides of the Docker socket because Flink forwards those paths to
sibling containers. Never replace this with a container-local path, expose the
socket to BuildKit, run Docker-in-Docker, disable Ryuk/Testcontainers or treat
a blocked root reactor as a pass. A green Maven diagnostic qualifies source
tests and artifact provenance only; it is not live CDC, replay, application or
hospital acceptance evidence.

Release packaging deliberately resets Ozone packaging `target/` trees to avoid
recursive/stale archive retention and cache duplication. Three consumerless
leaf packages whose outputs are reset are therefore not lineage-marker owners:
`ozone/ozone/maven-archetype`,
`ozone/ozone/samples/ozone-with-distro-properties` and
`ozone/ozone-demo-data`. All three remain in the existing unconditional
packaging selection, so both archetypes and the runtime demo-data JAR are still
built and validated on every Maven artifact run. Their expected missing target
markers must never expand the release build back to the complete reactor.

Lineage marker and `-pl` ownership is bounded by the same root `<modules>` and
active profile module graph as the Maven invocation. POMs retained under an
inactive profile remain source inventory but cannot enter the normal project
selection. A referenced active module whose POM is absent fails before Maven;
the lifecycle must not enable a deferred profile or use a full-reactor fallback
to conceal an invalid selection.

## Existing-release deployment

The default `build` command performs this sequence itself from the exact
detached source. For a `--build-only` candidate, explicit rollback or
recreation of an accepted Golden release, select and converge the exact
release in the canonical live scope through the same fail-closed lifecycle:

```bash
bash deploy/srx-compose.sh deploy-release <release-id>
```

`deploy-release` refuses a dirty primary checkout, resolves the selected
release's recorded source SHA into its own managed detached snapshot, and runs
from that exact source without moving the VPS `main` checkout. It first derives
per-service fingerprints from the rendered Compose model, immutable image IDs
and mounted release inputs. Exact matches keep their container IDs, except that
re-deploying the running release recreates every service bind-mounted into its
replaced runtime tree (plan reason `runtime-tree-replaced`); missing
legacy receipts, topology changes or observed drift take the full-convergence
fallback. Before `ready`, the lifecycle's `runtime-observation` step records
the containers and fingerprints from the release's own Compose model; the next
build plans from them. `release-status` observes containers only and never
rewrites fingerprints (D214). Within a trusted selective plan, a stopped or unhealthy long-running
service is added to targeted recreation; a `restart: no` one-shot is reusable
only while running or after exit 0. Historical Docker restart counts do not
invalidate otherwise current services. D20 snapshots those counts and fails if
any count increases during its stability window. Runtime observation validates local
services by matching the
container's immutable image ID to the active manifest unit with the same image
repository. A reused container may retain its originating release tag; the tag
does not override an exact ID match, while a missing repository or different ID
still fails closed. It owns Odoo database readiness, conditionally fences
`eip-odoo-openmrs`, and runs the full-addon upgrade only when the receipt in
the backup-owned Odoo checksum volume differs. One Odoo registry shell then
performs the selected-addon, clinical-request, doctor-fee and bed-occupancy
readbacks before any new EIP starts. It also holds `eip-openmrs-senaite` at zero
through OpenMRS, SENAITE profile and identity/authority convergence. It reads
exactly one release route JAR, starts that same pair and requires its
current-state cursor convergence before release-status, provenance and D20
inspect the enabled topology. O3 remains an independent post-proxy readback and
cannot prevent the server-side SENAITE pair from starting in collective mode.
It then owns
the initial Compose apply,
conditional Created-service convergence, all
release-owned reconcilers and module upgrades, required proxy recreation and the complete
readiness proof. Direct `activate` is prohibited; `up`, individual module
upgrades and individual reconcilers are diagnostic primitives whose success is
never release-ready or Golden acceptance evidence. Restarting the
proxy is part of the lifecycle because nginx resolves upstream addresses at
startup, so a recreated upstream can leave an old
address cached.

Targeted SENAITE and pair-service convergence uses the same selective service
owner with `--no-deps`. Exact reusable services keep their container IDs;
selected services recreate without traversing and reconsidering healthy
application dependencies.

The deployment-plan JSON `recreate` list is decoded as one real newline per
Bash array element before Compose receives it. A literal backslash-`n` joins
all names into one invalid service and is a failed `compose-convergence` gate;
never replace the array with shell word splitting or reconstruct the failed
selection manually.
An exact-reuse service that stops after planning fails its convergence gate
explicitly; the lifecycle never reports a successful skip from ambient shell
errexit behavior.

Keycloak's native readiness healthcheck has a two-minute start period, matching
the observed retained-startup window before its existing interval and retry
budget begins. The wrapper captures a failed initial Compose status and still
finalizes any newly created Analytics one-shot that has actually exited zero.
It then retains the original failure and runs one full convergence pass, while
the successful digest-bound one-shot consumes its existing receipt instead of
running again. After a successful initial call, the default build targets only
services still in `Created`, or skips convergence when there are none. Only the
later strict gates determine readiness. A failed, incomplete, old or
digest-mismatched one-shot is never recorded.

On a retained deployment, D20 reconciliation runs after the initial Compose
apply and any required convergence. Its release-integrity check intentionally
rejects old-release containers still running after pointer activation; running
it before Compose has recreated those containers is therefore a failed
deployment, not a reason to force or bypass the check. Cold empty-state staging
remains the separate procedure below.

OpenBao needs no prior manual step. Every `build` and `deploy-release` first
runs `secrets ensure`: on a fresh host it bootstraps a new OpenBao instance
(`OPENBAO_SETUP_STATE=BOOTSTRAPPED`, respecting `DEMO=true|false`), or verifies
and extends an existing instance (`OPENBAO_SETUP_STATE=VERIFIED`), then
materializes `/run/srx-his/secrets/application.env` (`0600`) and installs
`srx-his-openbao.service`. The wrapper never falls back to tracked sample
credentials. Odoo, OpenMRS, and the other native password owners receive the
OpenBao-materialized values cleanly on cold start.

See [OpenBao deployment-secret operations](openbao-deployment-secrets.md) for
initialization, AppRole custody, empty-state rotation, Odoo's canonical
master-password mapping and the distinction between materialization and runtime
consumption evidence.

Reconciliation provisions newly introduced roles/databases on both cold and
retained volumes. It uses an HMAC receipt and skips only when inputs, active
images and prior helper results still match. Do not force it merely because a
release was deployed. The coordinator intentionally preserves the helpers'
declared `service_healthy` dependencies: on a cold deployment it starts the
empty-volume PostgreSQL and MariaDB owners and waits for them before launching
any helper; `--no-deps` is prohibited on this path.

SENAITE's source profile is installed automatically for a fresh site, but its
native buildout does not re-import profile steps into an existing retained
site. The explicit SENAITE reconciliation reads the native Plone language
registry and skips when it is already current. On drift it runs only the
existing `senaite.core` `plone.app.registry` GenericSetup step, validates the
result before commit and aborts on mismatch. It never edits ZODB or a database
directly and it does not introduce another language owner.

The SENAITE EIP resumes only after those native owners and the exact O3 surface
have passed. On the first start without a modified cursor it scans the complete
native catalogue; on retained starts it inclusively catches up every newer
timestamp group. `SRX_SENAITE_ROUTE_BOUNDARY=PASS`, the EIP's
`SENAITE_CURRENT_STATE_CONVERGENCE=PASS`, and lifecycle
`SRX_SENAITE_CURRENT_STATE=PASS cursor=present` are all required. Failure or
timeout stops the pair and fails the release; never seed or reset the cursor by
hand.

Identity reconciliation renames/converges the retained realm and clients. The
Authority organization owner then applies its exact source-derived digest and
performs native readback. The separate managed-profile owner finally
reconciles both exact protected accounts and their direct client roles. After
the proxy restart, `managed-profile-sso-signin` signs `golden-test` and
`hospital-admin` into Odoo, OpenMRS, SENAITE and Superset through each real
public Keycloak flow (`seed-sekmet-user.sh <profile> --sso-signin`), because
each of them creates and role-maps an SSO user only at its first sign-in; it
reads back each application's session identity and fails closed.
`managed-profile-access-readback` then runs
`tools/verify-sekmet-access-profiles.sh` against the tracked native catalogues,
so `ready` requires both profiles' access in every application. The outpatient
cash desk then opens as `hospital-admin`'s Odoo user (HIS-0020 D181, D211,
D217). This
order is shared by default `build` and `deploy-release`; operators never
reconstruct it command by command. It does not seed patient/demo data or move
account ownership into the realm/client reconciler.

SENAITE initial and incremental current-state reconciliation requests
`complete=true` on the descending modified AnalysisRequest catalogue. Catalog
metadata exposes indexed `getClientSampleID`, while the existing boundary DTO
consumes canonical `ClientSampleID`; the complete projection supplies that
authoritative field before UID rehydration and cursor grouping. Do not add an
alias, skip a linked item or synthesize the cursor when the canonical field is
absent.

## Verification

Run the non-destructive runtime layers before any business mutation:

```bash
bash deploy/srx-compose.sh ps
bash tools/verify-d20-runtime.sh
bash tools/verify-o3-enabled-surface.sh
```

Then select the appropriate transaction, milestone or golden lane from the
[testing strategy](testing-strategy.md). Do not claim a release accepted from
container health alone.

### HIS-0020 R2 integrated campaign

For D99, first complete the bounded correction classes recorded by the
2026-09-13 R1/R2 completeness audit, then qualify the complete existing harness
without forming a candidate. Only then run one normal
`bash deploy/srx-compose.sh build` from the exact dependency-complete R2
`main`; do not build or deploy an R2 subsection. On that
same ready release, execute R1 foundation evidence first, then the applicable
T3 runtime, D20 transaction and T4 browser owners from the test catalog and
matrix index.

A failed owner does not stop unrelated safe evidence collection. Continue
independent owners, record unsafe dependents as `BLOCKED` by their exact
prerequisite, and collect the full safe result set before changing source. Each
failure is investigated against current upstream and all affected touchpoints
before a collective class correction. If correction is required, form one
corrected complete R2 release. LAB-05B cannot begin until the first complete
release proves the SENAITE request, result, returned-document and clinician-
acknowledgement replacement; its corrected release then proves the exact O3
module set and absence of both competing TestOrder writer surfaces.

## Golden acceptance on the canonical live deployment

Golden acceptance does not create or use a second deployment. Form, deploy,
converge and verify one exact `main` release in the canonical live project
`ozone-docker-compose` with state under `/opt/srx-his-state`. After every
required lifecycle, retained-data, integration, browser, rollback and
reactivation gate passes, operators may accept that already-running
release and record its immutable provenance evidence.

Do not create a second Compose project or second database/volume/network/EIP/Analytics
set for acceptance. If an additional public host family is enabled, route it to
the same canonical live deployment; a hostname family is not a deployment boundary.

The accepted state remains reproducible when containers are down because its
source commit, manifest, distro, image digests, versioned receipt, evidence
revision/tag and required backups are durable. Restore the canonical live
runtime only with:

```bash
bash deploy/srx-compose.sh deploy-release <accepted-release-id>
```

All releases are stored in canonical `/opt/srx-his-state/releases`.

## Rollback

Rollback means selecting one compatible retained completed release with
`deploy-release <release-id>`, which activates, converges and proves it through
the complete lifecycle before it can return `ready`. Retained database
migrations may make an older application release incompatible. After a release
whose `sourceRevision` descends from clinical-request boundary commit
`4dcd32bf9117e749998bc4363631af10915d2e8c` becomes active, both the outer
scheduler and activation owner reject selection of any target that does not
descend from that commit. Recovery is the identical release, a compatible
descendant or a forward correction. The paired doctor-expense fence uses
canonical main commit `da4782316409694851234dd433f5888ca279494c` once its
first retained completion exists. Never simulate rollback by retagging mutable images,
editing the active receipt or reconstructing convergence manually.

## Cleanup

Use only `tools/srx-gc.sh`; the installed daily timer remains its sole scheduled
mutating owner. It protects the active release, newest rollback, Golden
receipts, running images and every non-terminal candidate. Completed
content-addressed frontend/Maven contexts remain independent reusable inputs.

Dedicated-builder ordinary cache is compacted against the last successful
exact detached release build, not the current checkout or release history. Run
the deletion-free inventory of its already-recorded complement with:

```bash
bash tools/srx-gc.sh cache-compact --dry-run
```

This command does not resolve source or execute a build. A release-forming
`build` already submitted changed units normally and reused enabled units with
BuildKit `cacheonly` outputs from its immutable release plan, then recorded the
result/parent closure beside that exact release manifest. Apply its complement
with:

```bash
bash tools/srx-gc.sh cache-compact
```

The build lock serializes the sweep. Later Git advancement is irrelevant:
cleanup reads only the exact release-owned record closure, preserves
Docker-shared/in-use records and cumulative dependency/compiler cache mounts,
and verifies both that every planned ID disappeared and every retained ID
survived. It never runs a verification solve or recreates missing cache. Native
BuildKit GC stays disabled; the existing daily collector can only retry the
same recorded compaction after free space falls below its warning threshold.

Space is reported only as measured: filesystem figures and the dedicated
builder's on-disk state (`SRX_GC_BUILDER_STATE_BYTES`). Docker's reclaimable
and size estimates are not reported because they do not match what a prune
actually frees. A release image Docker refuses to delete is reported as
`SRX_GC_IMAGE_DELETE_FAILED` with Docker's reason; it is never retried silently.

Cleanup is semantic and exact: terminally superseded releases require a ready
successor; incomplete image namespaces require an absent completed manifest;
runtime distro copies must be inactive and unmounted; old state temp workspaces
must be unmounted and unreferenced by a process. In the shared/default builder,
only exact reclaimable legacy OpenBao compile records whose command and source
ancestor identify the retired build route are eligible. All OpenBao source
builds now use the dedicated builder under the build lock.

Broad Docker image, builder, container, system or volume pruning is
unsupported. Use `report` for the root/cache baseline, `periodic --dry-run` to
inspect exact non-cache targets and `preflight` to fail closed before a build.

## Direct live state reconstruction

Full destructive reconstruction is an explicit, operator-authorized maintenance
action. Teardown, build/deploy, patient-data reset, seed and verification are
separate operator actions. No verifier owns lifecycle control and demo seed is
never part of ordinary deployment.

When whole-project replacement is selected, first run the read-only target and
preservation check against the current active release. The destructive command
has no resume or EIP-quarantine mode:

```bash
export SRX_GOLDEN_EVIDENCE_DIR=/opt/srx-his-golden-evidence/<run-id>
bash tools/reset-live-golden-state.sh \
  --check \
  --expected-source <exact-new-main-sha> \
  --expected-release <current-active-release>
bash tools/reset-live-golden-state.sh \
  --confirm DELETE-LIVE-SRX-HIS-APPLICATION-STATE \
  --accept-no-data-rollback \
  --expected-source <exact-new-main-sha> \
  --expected-release <current-active-release>
```

A cold rebuild needs nothing the previous release left behind (HIS-0020
D200). The reset records that release's manifest, distro, receipts and image
IDs as found, present or absent, and fails if teardown changes any recorded
build fact (BuildKit is compared by its sorted record IDs, HIS-0020 D214) or if
any OpenBao state remains. With no active-release receipt left, for example
after an interrupted reset, run it with `--expected-release none` to remove
residual application state. A new VPS has nothing to reset: `build` owns the
empty-state bring-up, starting with the OpenBao setup state.

The current active release may be at an older source only when that source is a
Git ancestor of the exact new `main` reconstruction source. The reset records
both identities and the stale release-status receipt; it does not activate or
run application code from the newer checkout before teardown.

The reset also removes OpenBao (HIS-0020 D216): it disables and removes
`srx-his-openbao.service`, brings the `srx-his-secrets` project down with its
Raft and audit volumes, deletes the `/opt/srx-his-secrets-state` custody files
and the `/run` materialization, and fails its post-check if any of them remain.
It keeps the OpenBao source image. The next `build --cold` restores the tracked
setup state first, so the reset leaves nothing to do by hand. Secret rotation is
retired; `secrets rotate` is refused as historical.

Then form one inert candidate from accepted `main` in a detached build:

```bash
systemd-run --unit=srx-his-build-<run-id> --collect \
  --property=WorkingDirectory=/opt/srx-his \
  /usr/bin/bash deploy/srx-compose.sh build
```

The wrapper defaults `SRX_FRONTEND_SKIP_TESTS=true`; do not add it to ordinary
build invocations. Run comprehensive suites independently with
`bash deploy/srx-compose.sh build-check frontend-tests`. Explicit `false` is
reserved for deliberate diagnosis of the legacy coupled path and changes the
release input digest.

Poll the unit to a successful terminal state before activation. The wrapper
appends its exact repository root to Git's process-only command configuration,
including when it recursively enters an exact-source snapshot. Do not supply
`HOME`, add a global or wildcard safe-directory exception, or reproduce Git
configuration in the launch command. The wrapper creates no worktree for this
trust step; normal lifecycle execution reuses its fixed managed snapshot. Do
not start another build for an individual diagnostic; inventory the completed
build and runtime evidence first. Once the wrapper captures the exact snapshot
and releases `source-sync.lock`, later advancement of the primary checkout does
not stop or retarget that build.
The bare build command is deliberate: the component planner selects every
changed unit and affected consumer and reuses all other exact inputs. Supplying
the complete unit inventory would defeat that selection and misclassify reused
work as explicitly requested builds.

Comprehensive frontend tests are not release-build steps during HIS-0011.
Execute them only through the independent diagnostic target and read its
exported `summary.txt` verdict:

```bash
bash deploy/srx-compose.sh build-check frontend-tests
```

Do not alter production application behavior to satisfy a test unless the same
behavior is independently reproduced as a bug through its owning deployed
runtime path.

The reset deletes every application/backup volume, the ignored
`ozone/ozone-docker-compose/restic_data` backup directory, the active release
selection, live observation, and old reconciliation receipts. It preserves
completed candidates/releases and their distro artifacts, runtime distros,
source images, build worktrees, `.m2-distro-repo`, content-addressed
frontend/Maven contexts, the dedicated `srx-his` builder, and its BuildKit
cache. It records and compares the protected build inventory before and after
teardown. Repository source, `.git`, the OpenBao source image, and TLS
certificates are also preserved.
After the supported `down -v --remove-orphans`, the reset also enumerates
containers, volumes and networks carrying the exact
`com.docker.compose.project=ozone-docker-compose` label, revalidates that label
object by object and removes them. This closes one-off Restic backup containers
and retained default-off family volumes that are invisible to the current
Compose file set; it is not a Docker-wide prune.
There is no operational-data rollback and no automatic recovery loop.

Deploy the completed candidate through the same lifecycle. The configured
cold-start health grace gives OpenMRS its initialization window; the observer
does not restart or alter it:

```bash
bash deploy/srx-compose.sh deploy-release <complete-release>
```

The isolated RC1 OpenMRS health check retains the canonical
`/openmrs/health/started` endpoint, ten-second interval, five-second timeout and
100 retries. Its deployment overlay increases only the startup grace to 60
minutes because the first clean initialization completed in about 70 minutes;
the resulting total failure allowance is about 76 minutes 40 seconds. Upstream
Ozone and the application images remain unchanged. The independent observer allows 90
minutes total, reports every five minutes and fails after ten minutes without
initializer/import progress, or immediately on exit, OOM or restart. A Compose
health-budget failure remains diagnostic; do not restart a still-progressing
OpenMRS container.

After the complete stack is ready, choose reset-only, seed-only or reset then
seed using `reset-egypt-v2-data.sh` and `seed-egypt-v2.sh`. Neither is called by
the deployment wrapper or verifier. To verify the live stack after deployment,
run `bash tools/verify-d20-runtime.sh`, `bash tools/verify-egypt-v2-runtime.sh --wait`,
and `bash tools/verify-sekmet-access-profiles.sh --scope live`.
