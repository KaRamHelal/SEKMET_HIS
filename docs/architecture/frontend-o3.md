# O3 frontend architecture

O3 is the primary clinical frontend. New work extends the owning MFE through
its existing page, extension slot, workspace or modal. A backend module without
an O3 surface does not automatically authorize another MFE.

## Composition

- Root [`package.json`](../../package.json), `.yarnrc.yml` and `yarn.lock` are
  the sole Yarn project and own workspace dependency resolution. Nested
  `frontend-o3/**/yarn.lock` files are prohibited: Yarn treats one as a second
  project root when Turbo starts that package's command, disconnecting it from
  the canonical root install state.
- [`turbo.json`](../../turbo.json) owns task dependencies, inputs and cached
  outputs.
- Package entrypoints export lifecycle functions.
- `routes.json` owns pages, extensions, slots, workspaces and modals.
- `config-schema.ts` and O3 configuration APIs own configurable behavior.
- Resource modules/hooks own backend access; render components do not create
  parallel API clients.
- Carbon and shared OpenMRS packages remain the design and interaction system.

The image owns the assembled SPA. Deployment configuration is activated from
the release-scoped runtime distro at `/usr/share/nginx/html/configs`; the
frontend startup script substitutes only the deployment-owned public URL
placeholders there before nginx starts. That bind must be writable because
`sponge` replaces the rendered files in place. Its source must remain the
disposable activation copy, never the moving worktree or immutable manifest
distro.

Package-native tooling stays in place. The workspace contains Webpack, Rspack,
Jest, Vitest and Karma owners because imported packages differ; repository-wide
uniformity is not a reason to change a package's bundler or runner.

In production, the import map for the current page is an immutable page-lifetime
snapshot. `esm-dynamic-loading` shares one in-flight and resolved base-map read
across MFE loaders. Empty or rejected reads clear the snapshot so a later call
can retry. Development mode keeps current, default and next-page reads live so
import-map overrides retain their native behavior.

## Patient identifier presentation

OpenMRS remains the canonical owner of patient identifier types. O3 presents
identifier type `05a29f94-c0ed-11e2-94be-8c13b969e334` as `SEKMET Patient ID`
in English and `معرّف مريض سيكمت` in Arabic. The shared framework helper applies
this UUID-keyed label at O3 rendering boundaries, including patient banners,
registration, queue service, Form Builder and Implementer Tools.

This is presentation only. The OpenMRS identifier-type UUID and name, patient
identifier values, API/FHIR payloads, registration field keys and configuration
contracts remain unchanged. Every other identifier type retains its upstream
label.

## Service queue check-in

The Service Queues workspace owns the outpatient check-in presentation. Patient
search passes the canonical `service-queues-add-patient` origin into the exported
patient-chart visit form. The form reuses an active visit when one exists; otherwise
it creates the configured facility visit and invokes the queue extension callback
before closing. Queue location, service and priority remain queue-owned fields.
The distro maps the native EMR API term `emr.atFacilityVisitType` to the canonical
`Facility Visit` type (`7b0f5697-27e3-40c4-8bae-f4049abfb4ed`) through Initializer,
so O3 supplies that visit type automatically without a frontend fallback or alias.

For this origin the UI presents one `Check in patient` action. Routine visit status,
time, location, type and attribute controls remain available under `More options`.
The underlying Patient, Visit and Queue Entry records and their existing REST owners
remain separate. No service-queue route, API client, backend owner or navigation
section is duplicated.

The selected-patient workspace launches the registered visit-form child workspace
directly through Workspace2; it does not depend on a second extension-slot mount.
Queue-owned fields validate before a new visit is submitted. The combined window
closes only after both the visit and queue entry succeed. If queue creation fails
after the visit succeeds, the new visit is retained and the child form closes so
the parent resumes with that active visit; retrying then submits only the queue
entry. Offline queue-origin submission is blocked because the queue entry has no
supported offline owner.

## Emergency department (HIS-0028)

The emergency department reuses the same Service Queues check-in and the same
`Facility Visit`: a visit is the hospital attendance, so a clinic patient who
deteriorates is transitioned into `Emergency Triage` on the visit they already
have, and an admitted emergency patient continues on that visit in the ward
app. The department is one `Emergency Department` Location (a `Login Location`
and `Queue Location`, not a `Visit Location`) with two queues, `Emergency
Triage` and `Emergency Treatment`. Their queue-table definition omits the
outpatient payment column because emergency services never enter the D194
pre-paid consultation set; the emergency fee is an ordinary Procedure order
charged after care.

Acuity is only the native queue-entry priority (`Not Urgent`, `Urgent`,
`Emergency`). `basicPrioritySortWeightGenerator` ranks by the position in
`queue.priorityConceptSetName`, which names the SRX `Queue priority order` set
of those three native concepts, least urgent first. Both keys are owned by the
deployed SRX `queue-priority-order.xml` (HIS-0028 D15/D16; the OCL priority set
stores no order and the demo global-property file is not deployed). Re-triage is the native queue transition. Vitals stay
in the vitals app; the `Emergency Triage` form records presenting complaint and
mode of arrival. Admission uses the native `Ward Admission` form and the
clinician then ends the emergency queue entry, because admission keeps the
visit open. Other outcomes use the `Emergency Disposition` form; discharge home
is completed by End Visit, which closes the queue entry natively.

## Session location order

The login location picker (`/login/location`) is the shared styleguide
`LocationPicker`. `@openmrs/esm-login-app` `chooseLocation.locationOrder` is an
ordered list of Location UUIDs shown first; unlisted locations follow with demo
names last and the rest alphabetical, and a user's saved default still comes
first (HIS-0028 D14). The SEKMET order is Outpatient Clinic, Emergency
Department, the six inpatient wards, Hemodialysis Unit, Main Pharmacy, Community
Outreach. Main Pharmacy is a login location so pharmacists dispense from its
stock (HIS-0025 D35).

The picker also shows the native Location hierarchy (HIS-0027 S6). A listed
location whose FHIR `partOf` parent is also listed is nested beneath that
parent, collapsed by default behind a "Show more" toggle; the group holding the
selected or saved location opens automatically. A location whose parent is not
listed stays top-level, so the ten specialty clinics sit beneath Outpatient
Clinic while the wards (whose parent Inpatient Services is not a login location)
stay top-level. The configured order applies within each level. Search results
are flat and name the parent. The same shared component serves the order-basket
and programs-form pickers.

After the picker, `@openmrs/esm-home-app` opens the first dashboard that
`defaultDashboardPerRole` maps from the user's roles. The `ward` dashboard is
chosen only when the session location carries the `Admission Location` tag
(the tag the ward app uses to recognise a ward); at a bedless clinic, the
pharmacy or the emergency department the next mapped role's dashboard applies,
then `service-queues` (HIS-0025 role-aware landing L8). Role conflicts
themselves remain the assigned-workplace problem of HIS-0025 D20.

## Hospital administration in O3

Hospital staff run every administration function below in O3, with the
privileges the hospital assigns in SEKMET IAM and no developer step (HIS-0034).
Each function has exactly one owner; extend it rather than adding a page, and
never reintroduce the retired surfaces listed after the table. System
Administration (app menu) lists every page through cards in
`system-admin-page-card-link-slot`; card and in-app links build URLs with
`window.getOpenmrsSpaBase()`, because `${window.spaBase}/x` yields a
host-relative `//x` link when `SPA_PATH=/`.

| Function | O3 owner and route | Backend owner | OpenMRS privilege |
|---|---|---|---|
| Wards: create, edit, bed layout, retire | `esm-bed-management-app` `/bed-management/wards` | core `location` (with every required location attribute, including the Arabic location name) then Bed Management `admissionLocation` (`bedLayout`, `DELETE` retires) | `Edit Admission Locations`, `Manage Locations` |
| Beds: add, edit, delete (occupied beds refused) | `esm-bed-management-app` `/bed-management/bed-administration` | Bed Management `bed` | `Edit Beds` |
| Bed types and bed tags | `esm-bed-management-app` `/bed-management/bed-types`, `/bed-tags` | Bed Management `bedtype`, `bedTag` | `Edit Bed Type`, `Edit Bed Tags` |
| OCL subscription, imports, import details | `esm-admin-openconceptlab-app` `/ocl` | Open Concept Lab REST | as the module declares |
| Metadata sources and term mappings, including removing a mapping's target; mappings core workflows read (for example `emr.primaryIdentifierType`) show a warning and need confirmation | `esm-system-admin-app` `/system-administration/metadata-mapping` | Metadata Mapping `metadatamapping/source`, `metadatamapping/termmapping` | `Manage Metadata Mapping` |
| Patient flags, priorities, tags; flagged patients per flag; filter by tag; re-evaluate one or all | `esm-patient-flags-app` `/patient-flags-admin` | Patient Flags `patientflags/flag`, `priority`, `tag`, `patientflag?flag=` | `Manage Flags`, `View Patient Flags`, `Manage Patient Flags` |
| Switch a flag off or on for one patient | chart flags list, Edit flags workspace | `DELETE patientflags/patientflag/{uuid}`; REST undelete `POST {"deleted":"false"}` | `Manage Patient Flags` |
| Saved patient queries used as flag rules | `esm-cohortbuilder-app` | reporting `adhocdataset` | as the module declares |
| Appointment service hours and weekly schedules, for the whole service or one provider | `esm-appointments-app` **Clinics & schedules** workspace (`appointment-service-hours-workspace`, opened from the Appointments dashboard): pick a clinic, then one of its services | Appointments `appointmentService` (whole definition; removed rows are posted back `voided`) | `Manage Appointment Services`, `Get Providers` |
| A clinic's services: name, Arabic name, specialty, duration, clinic | **Clinics & schedules** Add/Edit service | Appointments `appointmentService`, with the Arabic name as the native "Arabic service name" attribute (HIS-0027 D7) | `Manage Appointment Services` |
| Specialty clinics: add, rename with English and Arabic names, retire, optional walk-in queue | **Clinics & schedules** Add/Edit clinic | REST `location` (child of Outpatient Clinic, `Login`/`Queue`/`Appointment Location` resolved by name, required Arabic attribute) and `queue` for a billable consultation service | `Manage Locations`, `Manage Queues` |
| Clinic filter and clinic-first booking | Appointments dashboard **Clinic** selector (sets the existing service filter to the clinic's services); booking form narrows services to the chosen clinic, moves to a chosen service's clinic, lists doctors scheduled that day first and shows the day's service hours without refusing | Appointments and FHIR2 `Location` (Arabic clinic names, decision 0016) | `Manage Appointments` |

Behaviour that owners rely on:

- A staff flag rule is a query saved in the Cohort Builder: the flag's criteria
  is the reporting `PatientDataSetDefinition` UUID, every row filter must match,
  and a query without filters flags nobody. SQL and Groovy rules need core
  `SQL Level Access`, which only the technical profile holds; O3 hides their
  edit, re-evaluate and delete actions from everyone else and the service
  refuses the save.
- Saving a flag evaluates it for every patient. A flag switched off for a
  patient is a voided patient flag and stays off through every later
  evaluation (flag save, Re-evaluate, Re-evaluate all, and the evaluation that
  follows clinical data changes) until staff switch it on again.
- Metadata that Initializer seeds is edited here by staff, and staff edits win
  over later seeding; see
  [hospital location metadata onboarding](../operations/hospital-location-metadata-onboarding.md).
- Appointment scheduling metadata is optional (HIS-0020 D228). Empty service
  hours and no weekly schedule accept bookings at any time; a provider without
  a schedule of their own works within the service schedule; a physician with
  no specialty assigned can be booked. Only configured data that the booking
  contradicts refuses it.
- The language is chosen on the shared `/login` page; O3 has no separate
  language switcher. The wards, beds, metadata mapping and patient flags pages
  and their dialogs are translated into Arabic and verified by the matrix below.

Retired in HIS-0034 S6 and not to be restored: the Bed Management, Open Concept
Lab and Metadata Mapping OWAs with their packaging, LegacyUI links and reactor
cache lanes; the Patient Flags LegacyUI pages, portlet, dashboard extensions,
Reference Application fragment and app definitions, and its properties API.
Metadata Mapping's LegacyUI `configure.form` (local concept source) remains.
The release acceptance matrix is
`testing/ozone-e2e/matrices/o3-hospital-administration-release-acceptance.md`
and its Playwright diagnostic is
`testing/ozone-e2e/e2e/tests/openmrs-hospital-administration.spec.ts`.

## Responsive layout

Viewports from 0 through 600 CSS pixels receive the shared `useLayoutType()`
hook's `tablet` result, not a distinct `phone` result. The 601–1023 tablet
result and both desktop results are unchanged. The public `LayoutType` union,
`isDesktop()` contract, breakpoint constants, body classes and phone-only CSS
remain present; the `phone` member is retained on the type for source
compatibility but the hook no longer emits it. This is the smallest native
correction for phone widths falling through tablet-only compact component
branches onto desktop-sized panes (`HIS-0018-D-25`). A route-specific phone
regression after this central change is a new, separately scoped correction,
not evidence to reintroduce a distinct phone layout result.

## FHIR type definitions

`@types/fhir` is pinned at `0.0.31` (STU3 ambient ownership) and is not
migrated to `fhir/r4` imports, deliberately. Upstream `openmrs/openmrs-esm-core`
pins the same version and shows no migration in progress, so diverging here
means permanently carrying drift from a fork this repository re-imports.
`@types/fhir@0.0.44`+ replaces the global ambient `fhir` namespace with
per-release modules (`r4.d.ts` exporting `namespace fhir4`, and so on), so
bumping is not incremental: every consumer of the global namespace breaks at
once, and a repository-local ambient shim cannot substitute cheaply because
TypeScript's auto-inclusion of `node_modules/@types/*` does not extend to it.
Three known type mismatches between the STU3 dictionary and live R4 server
behavior (`FhirR4Observation`/`FhirR4DiagnosticReport` in
`esm-patient-orders-app`, and a hand-rolled `FHIRObservationResource` in
`esm-patient-tests-app`) are the correct, deliberate local response to the
pinned dictionary and must not be "cleaned up" as accidental duplication
(`HIS-0022-D-25`). Revisit the pin only when upstream moves off `0.0.31`, or a
named external consumer requires a resource whose STU3 and R4 shapes genuinely
diverge.

## Production and tests

Production build inputs deliberately exclude tests, mocks, runner setup and E2E
files. Test tasks include shared mock files because they are behavioral inputs
to the test environment. The build and test caches therefore invalidate
independently.

The aggregate frontend test lane excludes framework aggregate packages from
Turbo and runs their applicable suites through their dedicated owners. One
central CPU budget controls package concurrency and per-package workers so the
two levels cannot multiply into an unbounded process count. The VPS default is
three packages by two workers; lowering either existing runner input is
supported when a focused diagnostic needs stricter isolation.

Mocks must match the real public export/type surface, remain test-only and avoid
reimplementing framework semantics. A test isolation, lifecycle or performance
failure is repaired in test infrastructure first. If a test exposes a real
production defect, reproduce and repair that defect separately; production
behavior is never changed merely to satisfy a mock.

The diagnostic frontend inventory runs every gate and exports per-gate logs
even when tests fail. Its zero exit code is not a pass; `summary.txt` is the
verdict. The ordinary production gate remains fail-fast.
`SRX_FRONTEND_SKIP_TESTS=true` is the explicit, input-digested production-build
default, never an implicit retry or hidden skip. Comprehensive suites run only
through the independent `frontend-tests` target while their inherited debt is
open; explicit `false` is a diagnostic opt-in to the legacy coupled path. The
marker, policy input and independent failing-suite receipt remain evidence;
production assembly and deployed intended-functionality replay are still
mandatory. A reproduced behavior regression is a blocker regardless of this
separation and requires a verified source repair.

LegacyUI is outside this workspace's supported clinical presentation. It is
still built, packaged and loaded for administration/compatibility handoff and
must not be deleted or advertised as another clinical frontend. Functions that
have an O3 owner in [Hospital administration in O3](#hospital-administration-in-o3)
are not offered in LegacyUI.
