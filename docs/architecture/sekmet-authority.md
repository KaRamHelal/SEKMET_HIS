# SEKMET Authority architecture

## Purpose

SEKMET Authority is the hospital's organizational access layer. It answers a
small administrative question: which approved bundles of existing application
access should this login receive? It does not replace Keycloak, OpenBao or any
application's native roles, privileges, record rules, workflows or audit.

The executable authority is `contracts/sekmet-iam/manifest.json`. It enumerates
the contract and documentation paths while Git owns content integrity and
history. `applications.json` records lifecycle and owner;
`inventory/*.lock.json` records every currently known native access model;
each inventory's `sourcePaths` names the source from which those facts were
examined; `access-models.json` supplies the hospital collections; and
`touchpoints.json` names every propagation and readback boundary.

This page is the canonical human entrypoint for IAM. The manifest is the
machine authority; this page explains how to find and interpret every moving
part. “IAM” is not one service in this repository. It is the composition of
identity, OpenMRS authentication lifecycle, application-native authorization,
organizational collections, reconciliation and runtime readback described
below. Those layers are deliberately not interchangeable.

## Layer ownership and execution path

| Layer | Sole owner | Executable entrypoint | May mutate | Must not own |
|---|---|---|---|---|
| Public login and SSO | Keycloak realm `sekmet` | `ozone/ozone/distro/configs/keycloak/realms/sekmet-realm.json` and `tools/reconcile-sekmet-identity.sh` | identities, credentials, sessions, clients and token role claims | application privileges or deployment secrets |
| Deployment-secret custody | OpenBao | `contracts/deployment-secrets.yaml` and transient `/run/srx-his/secrets/application.env` | declared secret values in OpenBao only | staff identities, roles or application ACLs |
| OpenMRS request authentication | OpenMRS Authentication OMOD | `platform/openmrs-module-authentication` plus `authentication.*` runtime properties | OpenMRS login/session lifecycle and authentication-event tracking | Keycloak identities or native role meaning |
| Keycloak-to-OpenMRS bridge | OAuth2 Login OMOD | `KeycloakOAuth2WebAuthenticationScheme`, `OAuth2UserInfoAuthenticator` and `OAuth2LoginController` | exact OpenMRS user, native-role and provider projection after verified Keycloak authentication | the Core authentication scheme, new privileges or collection policy |
| Native authorization | Each owning application | OpenMRS roles/privileges, Odoo `res.groups`/ACL/rules, SENAITE roles/rolemaps/workflows, Superset FAB roles/permissions | only its own native authorization state | another application's roles or hospital bundles |
| Hospital organization | SEKMET Authority | `contracts/sekmet-iam`, `tools/reconcile-sekmet-authority.py` and the thin portal | Keycloak collection groups, approved composites and operator workflows | passwords, application ACLs, policy decisions or a second database |
| Protected demo identities | Managed-profile scripts | `tools/sekmet-access-profiles.sh` and `tools/seed-sekmet-user.sh` | the two declared Keycloak accounts and their exact direct client roles | ordinary portal collections or native-role definitions |
| Runtime proof | Read-only verifiers | `tools/verify-sekmet-authority.py`, `tools/verify-sekmet-access-profiles.sh` and application-specific native readback | nothing | repair, reconciliation or acceptance by container health |

### Delegated IAM audit in Keycloak

Keycloak Admin Events remain the sole durable audit record. The Keycloak
26.4.5 image builds the SEKMET `sekmet-audit-jpa` provider from
`platform/sekmet-keycloak-audit/` and selects it as the default native JPA
event-store provider. It enriches the original Admin Event row in Keycloak's
existing `DETAILS_JSON`; no portal database, listener copy, second event or
cross-application route is involved. `authDetails.userId` continues to name
the service account that actually called the Admin API.

After a real operator signs in, the Authority portal retains the verified
Keycloak subject in its opaque in-memory session. It checks the operator's
current enabled state and roles before each write, then signs a short-lived
`X-Sekmet-Delegation` assertion using its existing confidential-client secret.
The assertion binds the human subject, one UUID correlation for the full
portal transition, a fresh UUID nonce, issue time, method and exact raw Admin
REST path/query. Only Authority service-account writes require it. The native
provider verifies the signature, request binding, nonce and enabled human
identity before persistence; it rejects an absent, forged or replayed claim.
The event stores `sekmet.delegatedActorId`, the Keycloak-resolved username,
`sekmet.correlationId` and `sekmet.outcome=success`. It stores no assertion,
token, client secret or request representation. Other Keycloak callers retain
their native audit behavior. Both `sekmet-50` and `sekmettest` remain valid
human operators but cannot be edited as portal targets.

Keycloak 26.4.5 emits an Admin Event when a REST mutation succeeds. A failed
REST call has no committed Admin Event; the portal uses the same correlation
for its operational error diagnostic. The native 30-day admin-event retention
and Keycloak database backup cover enriched rows. A source build or realm
readback alone cannot prove attribution: a real portal mutation and the
read-only delegated-event verifier must pass on the exact ready release.

The OpenMRS browser/API chain is exact: the proxy reaches OpenMRS;
Authentication's filter selects the one configured `keycloak` web scheme;
OAuth redirects or validates a bearer/JWT credential against Keycloak;
OAuth synchronously resolves every claimed native role before replacing the
OpenMRS user's roles and provider state; OpenMRS then enforces its own effective
privilege closure. O3 and LegacyUI consume that authenticated OpenMRS context;
neither frontend owns authentication or authorization.

For an unauthenticated browser request Authentication redirects to OAuth's
`/oauth2login` challenge. For configured REST/non-redirect paths it returns
`401` with the same challenge in `Location`. The OAuth module owns callback,
claim parsing, user/provider projection, service-account JWT handling, and
Keycloak logout through its `WebAuthenticationScheme` implementation
(`KeycloakOAuth2WebAuthenticationScheme`). Authentication owns request
filtering, session regeneration, success/failure tracking, and the single Core
scheme (decision 0018). On the laboratory side, SENAITE pairs `ftw.oidcauth`
role projection with Plone's native `ILanguageSchema.use_request_negotiation`
adapter hook so both identity roles and session language arrive through native
Plone mechanisms without introducing custom cookie or session layers.

## Application projection matrix

| Application | Claim source | Projection adapter | Native enforcement owner | Convergence | Readback authority |
|---|---|---|---|---|---|
| OpenMRS/O3 | `sekmet-clinical` client roles | OAuth2 Login resolves the complete role set and provider marker | OpenMRS roles, inheritance, privileges and provider roles | each login; missing claimed role rejects authentication | exact user roles and effective privilege closure |
| Odoo | `sekmet-erp` client roles | `erp/odoo-sso-user-roles/models/res_users.py` resolves English `res.groups.full_name` and replaces direct groups | Odoo implied groups, ACLs, record rules, menus and company rules | each login; any missing requested group rejects assignment | direct/effective groups, model ACLs and applicable rules |
| SENAITE | `sekmet-laboratory` client roles | assembled `ftw.oidcauth` allowlist | Plone/SENAITE roles, permission maps, acquisition and workflows | each login | native member roles plus runtime role/permission/workflow inventory |
| Superset | `sekmet-analytics` client roles | `analytics/superset-sso/srx/security.py` allowlist | Superset/FAB roles, permission-view pairs and resource access | each login | native user roles and governed resource probes |
| Authority portal | `sekmet-authority` client roles | server-side OIDC session in `platform/sekmet-authority-portal/authority.py` | Keycloak fine-grained admin permissions plus server-side protected-target checks | each operator login | exact service-account grants, managed branches and protected-user rejection |
| Orthanc | `sekmet-pacs` client roles | internal `orthanc-auth-service` | Orthanc native route permissions | protected-profile reconciliation and ordinary user login | exact client roles and mounted native permission policy |

Role strings are contracts, not aliases. A missing native role is a failure or
an omitted capability; no adapter renames it, broadens it, or changes the
application to accept a collection.

SEKMET IAM composes roles per login, not per application. One login may receive
an approved union spanning OpenMRS, Odoo, Orthanc, SENAITE, Superset and
Authority. Supplied collections are organizational
ways to select those exact native-role projections; the resulting Keycloak
client-role set is per user. Applications never receive the collection or
cross-application model and never change their native role semantics for it.

### Machine-principal projection

Machine principals use the same desired-state and Keycloak claim-projection
boundary but are not staff collections. Their exact non-assignable records
live in the existing `internal-services` inventory, are reconciled only by the
release identity owner and are never listed or mutable in the Authority portal.

The existing `eip` client and `service-account-eip` remain the shared
upstream EIP trust domain. When Orthanc is enabled, that principal receives
only the existing `sekmet-pacs` client role `Radiology Technician`. The
identity reconciler installs the existing PACS client-role mapper on the `eip`
token issuer so the role appears in the `realm_access.roles` claim already
consumed by the unchanged Orthanc authorization service. It also installs the
native Keycloak audience mapper that adds the authorization service's existing
`account` audience to that access token. This changes only the issuer contract;
the Orthanc application, its roles and the authorization service remain
unchanged. Orthanc sees only its
native role and permissions; it has no knowledge of SEKMET IAM, collections,
other application roles or the machine-principal contract.

The lifecycle removes that exact role and both mappers when Orthanc is disabled.
`Admin`, `Hospital Administrator`, human groups, portal visibility, a realm-role
alias and raw token/secret evidence are prohibited for the machine principal.
The native `Radiology Technician` role remains unchanged: its existing view,
download and upload permissions are the accepted minimum available native
closure. A narrower native role or route-specific client/secret requires a new
recorded decision.

## Executable IAM map

The current contract defines 40 assignable staff jobs and 24 bilingual
hospital departments. A collection is the job and its native grants; Keycloak
managed-group membership identifies which jobs the person actually holds.
`sekmet.department` identifies the department. `sekmet.workplace` identifies
one exact declared collection/application/workspace triple. The launcher
resolves its URL from the contract and shows every other held desk as a card;
it never grants native access or accepts an arbitrary URL.

| Jobs | Native application doors |
|---|---|
| Doctor | OpenMRS and narrow Orthanc image view |
| Nurse, Registration Clerk, Ward Admitting Clerk, Radiology Scheduler | OpenMRS |
| Pharmacist | OpenMRS dispensing; Odoo pharmacy stock, prices and counter sales |
| Lab Manager, Technician, Reception Clerk | SENAITE; reception also has Odoo cashier |
| Finance Officer, Financial Manager, Billing Cashier, Storekeeper, Inventory Manager, Procurement Officer | Odoo |
| Human Resources Support | Odoo's native Employees, Attendances, Expenses, Recruitment and Time Off applications |
| General Manager | Superset operational reads and bounded Odoo discount/refund approval |
| Medical Manager | OpenMRS clinical administration and treating authority, Superset reads; no IAM grant |
| Analytics Viewer, Analytics Author | Superset read or author authority respectively |
| Radiologist | OpenMRS patient search/reporting and Orthanc image view |
| Radiology Manager | Superset reads and Orthanc image view |
| Radiology Technician, PACS Administrator | Orthanc acquisition or PACS operations respectively |
| Clinical Administrator | OpenMRS and SEKMET IAM |
| Hospital IT Clerk, Hospital IT Administrator | SEKMET IAM with distinct assignment authority |
| Other named support jobs and Medical Records Clerk | Authenticated `/apps` staff home, with no native clinical or business grant |

The launcher-only support row records employees in units whose specific software
workflow is not currently supported; it does not manufacture access. The HR
collection uses Odoo's existing native groups and Employees action. A person may hold a
union of jobs, but a shared native role does not make them a holder of another
collection. The portal uses exact group membership for job cards and native
client-role readback for application authorization. `sekmet-50` receives the
complete ordinary collection union without being an assignable recipe; both
protected profiles remain separately reconciled and verified.

`applications.json` joins on `keycloakClientId`, never the short `publicClient`
label. O3 session location is a separate shift context; it is not silently
selected from the staff department or the desk assignment. A granted application
that is disabled in this deployment is shown unavailable and the stored primary
assignment is retained for correction or later restoration.

## Current IAM inventory

The inventory locks under `contracts/sekmet-iam/inventory/` distinguish
existing native models from active projections and dormant catalogues.

### Keycloak

The realm has active `clinical`, `erp`, `lab`, `analytics`, `pacs`, and
`sekmet-authority` clients. Orthanc's composition boundary enables the
existing `pacs` client by default. Source declares the
`/sekmet/system-collections`, `/sekmet/local-access-models` and
`/sekmet/protected-profiles` branches. The complete client-role and group lists,
including all 25 Odoo roles, are in `inventory/keycloak.lock.json`.
`hospital-admin` and `golden-test` remain protected direct-role profiles owned
by the existing scripts, not ordinary collections.

Cold realm import and retained-realm convergence have one source contract. The
existing env-substitution service renders the OpenBao-owned Authority UUID and
secret into the canonical realm file for a new database. Because Keycloak
skips realm import when `sekmet` already exists, the existing identity
reconciler creates or converges that same confidential client, exact UUID,
native settings and two client roles before organization reconciliation. It
passes the secret only as transient process environment and a mode-0600
temporary JSON payload inside the Keycloak container; it never prints the
value or places it in a command argument. The organization reconciler still
owns groups and fine-grained permissions, not client identity.

### OpenMRS/Ozone

The runtime catalogue records all 33 existing roles, 349 privileges, 21
inheritance edges and 1,107 direct grants from the captured active release.
The snapshot records actual native state without a candidate Initializer overlay. It records direct and effective
closures, not a selected role-name list.

OpenMRS Core 2.8.8 owns `ProviderRole`. The legacy
`openmrs-module-providermanagement` module is not assembled or activated.
The current OAuth controller already resolves the canonical Prescribing
Clinician provider-role UUID. Order Expansion is assembled for additional
native order types; it is not prescriber authorization.

The late Initializer catalogue defines the exact ordinary containers Doctor,
Nurse, Registration Clerk and Pharmacist. None inherits `Privilege Level:
High`, `Privilege Level: Full` or `System Developer`. Doctor receives native
`Add Orders`; Nurse does not, because the installed platform has no native
primitive that separates laboratory from medication order origination. The
native-gap rule omits that capability instead of inventing a privilege or
granting broader authority.

The same catalogue removes the deprecated Stock `Inventory Dispensing`
inheritance from Pharmacist and gives it the native MedicationDispense read,
create, substitute, and edit task privileges required by the O3 clinical
workflow; deleting a dispense stays denied. Pharmacist is one unified job
whose collection also grants the Odoo `Pharmacist` group for pharmacy stock by
location and lot, prices, and counter sales (superseding the retired Pharmacy
Counter job). The Authority reconciler folds any retained Pharmacy Counter
group into Pharmacist, moving its members, their primary desk, and saved
combinations that named it.

The four ordinary containers also hold the queue privileges their work
requires. The patient queue is a clinical instrument, not an administrative
one: a nurse calls the next patient, a registration clerk places an arrival in
a queue and a pharmacist moves a prescription through dispensing. All four hold
`Get Queues`, `Get Queue Entries` and `Manage Queue Entries`; nurse and
registration clerk additionally hold `Manage Queue Rooms`, because room
assignment is front-desk and triage work. Pharmacist does not, having no room
to assign. Leaving queue management to Hospital Administrator alone would have
meant the hospital owner personally calling patients, which is why it was not
preserved. The catalogue's direct privilege counts are Doctor 91, Nurse 86,
Registration Clerk 46 and Pharmacist 24; `tools/verify-sekmet-access-profiles.sh`
reads back the exact closures and is the authority over these numbers. Hospital Administrator no longer inherits `Stock Administrator` or
any of the 19 Billing-module cashier, discount, refund, metadata or timesheet
privileges. It retains the narrow read-only ERP/FHIR boundary (`Get ERP
objects`, `Get ChargeItemDefinition`, `Get InventoryItem`, `Get Invoice` and
`View Patient Financial Status`) while finance and inventory mutation
authority belongs to Odoo.

Doctor holds only `Get ChargeItemDefinition` and `Get InventoryItem`, and
Pharmacist holds the same two for Dispensing. Upstream Ozone creates both and
makes FHIR Proxy require them without assigning them to a role; their consumer
is the O3 order basket's patient-specific price and location-aware
available-to-dispense hints. Doctor does not receive `Get Invoice` or `Get ERP
objects`. Doctor also holds native `View OrderTemplates` so drug search can
read order templates; it does not hold `Manage OrderTemplates`.

The source-built `sekmet-authority` OMOD is only a read-only startup validator.
It declares exact package/version dependencies on Initializer and EMR API,
packages the authoritative CSV bytes, and validates the four role UUIDs and
closures after dependencies start. It creates no privilege, mutates no role,
advises no service and changes no request behavior. Activation fails if the six
removed `SEKMET: Place ...` privileges reappear or closure drifts. The complete
module contract is in `platform/openmrs-module-sekmet-authority/README.md`; the
reusable module rules are in
`docs/architecture/srx-openmrs-module-standard.md`.

### Odoo

The current adapter projects exact `res.groups.full_name` values for Settings,
Sales, Inventory, Billing, Billing Administration, Purchase, Employees,
Attendances, Expenses, Recruitment, Time Off, Maintenance, Manufacturing, Point
of Sale, Dashboard, Credit Control, Financial Risk, bank validation, contact
creation and the six `srx_hospital_finance` roles: Billing Cashier, Finance
Officer, Pharmacist, Storekeeper, Inventory Manager and Procurement Officer.
Those six roles are the ordinary hospital finance and inventory assignment
surface; the broad generic Inventory and Invoicing groups are not substitutes.
Odoo retains all implied-group, ACL, record-rule and menu authority. The adapter
resolves the complete requested group set before mutation and rejects
login/assignment when any required native group is missing.

### SENAITE

The source catalogue contains 21 roles, 133 permissions, 131 role-map
assignments, 21 workflows and the two assembled runtime overrides that keep
`Manage users` and `FTP access` on Manager only. OIDC admits exact native names.
LabManager, Analyst and LabClerk are active assignable containers; SENAITE
remains the sole clinical LIMS.

### Superset

The prior native lock captures the six-role Superset baseline. Current source
reconciles separate `Hospital Analytics Viewer` and `Hospital Analytics Author`
roles with dataset reads versus chart/dashboard writes. Stock Gamma remains an
inventory role without the datasource closure needed by a staff viewer.
Technical Admin and SQL Lab remain outside ordinary staff collections, and the
runtime verifier reads back native role closures against the deployed instance.

### Orthanc and excluded retained internal families

Orthanc/PACS source now declares `Clinical Image Viewer` for Doctor,
Radiologist and Radiology Manager and a separate `PACS Administrator` for the
hospital operations job. The existing Radiology Technician role keeps its
view/upload/worklist authority. Technical Admin and the older Hospital
Administrator preset are not ordinary role recipes. PACS availability remains
conditional; the new roles need browser OIDC and native authorization readback.
SENAITE is the only LIMS. EIPs, machine principals and OpenBao remain
restricted inventory rather than staff jobs.

## Supplied hospital collections

`contracts/sekmet-iam/access-models.json` is the one staff-job and department
catalogue. Its active bilingual collections retain the original jobs and add
management, ward admission, radiology, analytics authoring, native HR work and
launcher-only support jobs. The current native projection and workplace of
each job are in that contract and its inventory locks; this page does not keep
a second role list or privilege closure.

Collections compose by union. A saved hospital model only names active supplied
collections and resolves to their native groups; it creates no runtime group or
raw native-role picker. A launcher-only support collection legitimately projects
zero native application roles; HR Support is an Odoo job, not launcher-only.
The account transition
verifies the selected groups, exact native role closure, department, primary
desk and provider prerequisites before enabling a login. Removing all groups
leaves the account disabled. A later unavailable desk is displayed without
silently reassigning it.

`golden-test` (`sekmettest`) and `hospital-admin` (`sekmet-50`) are protected,
nonassignable profiles. The first remains the technical diagnostic maximum;
the second receives the complete ordinary hospital collection union while
excluding developer/deployer-only authority. Both are reconciled and read back
together. A General Manager is an ordinary, bounded job and never stands in for
`hospital-admin`.

## Expansion lifecycle

`module-specialties.json` is the fail-closed module boundary. It derives the
current assembly only from the generated application component lock, then
requires every assembled OpenMRS OMOD, O3 MFE, SENAITE
distribution and Odoo addon to appear exactly once. A module either names its
complete native inventory models and propagation touchpoints or is explicitly
classified as delegating authorization to the native application. The complete
surfaces also require every native OpenMRS, Odoo and SENAITE model to belong to
exactly one assembled specialty module. O3 is presentation-only and is
forbidden from claiming authorization models.

This is deliberately a manifest rule in the existing IAM validator, not a
runtime service. Adding an assembled module, removing a module, adding a native
role or assigning a role to another application's module all fail static
publication until the declaration, native inventory and touchpoint ledger agree.

For Odoo, `deploy/application-component-lock.json#assemblies.odoo` is the sole
resolved source-assembly authority. Its `configuredAddons` projection is the
complete 137-addon IAM exact-cover: 18 modules own native access specialties and
119 explicitly delegate authorization to Odoo. `resolvedSourceClosure` must be
the same 137-name set; no dependency or auto-install module may remain an
implicit selection. `retainedUnassembled` keeps dormant source discoverable
without making it active. The compiler still reads selection intent from
`deploy/golden.env` and the conditional SSO Compose overlay; IAM never reparses
those inputs. The release lifecycle installs and upgrades that selection and
fails before readiness unless every selected native `ir.module.module` record
reads back `installed`.

When an OpenMRS module or another application adds roles:

1. Add the module to its canonical assembly and classify it in
   `module-specialties.json`; undeclared assembly is a hard failure.
2. `discover` produces a candidate inventory; it never changes authority.
3. A human reviews the native owner, exact identifier, inherited closure,
   lifecycle, adapter and readback.
4. Attribute every new native model to the specialty module, update the
   relevant inventory lock and manifest path index, and never use another
   application's model.
5. Extend or add a supplied collection and all affected touchpoints.
6. Keep the collection planned until projection and native authorization tests
   pass on the deployment host.
7. Let the default `build` or `deploy-release` lifecycle derive and apply the
   exact source digest, then require Keycloak and native application readback
   before `ready`; never apply the organization contract as a post-deployment
   operator step.

An application moves from default-off only under its own activation authority.
Inventory presence never activates it.

## EIP boundary

IAM changes do not cross application domain ownership and create no new EIP
route. Existing EIPs continue to observe domain records only after the owning
application has authorized and committed them. If a future Authority feature
moves domain data, it must use the existing application-pair EIP or obtain a
new recorded boundary decision.

## Touchpoint and propagation ledger

`touchpoints.json` names TP01–TP19 from manifest validation through Keycloak,
each native adapter, OpenMRS catalogue validation, portal operations, OpenBao,
serialized release deployment, and launcher navigation filtering. Every row
names source, hops, consumer, readback, failure, and rollback. A repair is
incomplete until every affected row is updated and verified; container health
alone is never propagation evidence.

The native OpenMRS catalogue repair follows these named propagation points:

| Touchpoint | Source | Propagation | Readback / failure |
|---|---|---|---|
| TP01 | Git-versioned IAM inventory | manifest validator and static OMOD guard | Reject missing paths, invalid structure, unknown references or semantic drift |
| TP03 | four ordinary role collections | Keycloak composite and clinical client claim | Reject any renamed or partial projection |
| TP04 | clinical client role claim | existing oauth2login complete-set resolver to native role | Reject login if any role is absent |
| TP05 | exact ordinary native roles | native role and privilege closure | Read back exact effective privileges; reject protected inheritance |
| TP06 | late Initializer CSV and installed primitives | dependency-ordered read-only OMOD startup validation | Match digest and database closure; reject invented privileges without mutation |
| TP18 | accepted source SHA and source-built OMOD | reactor, Ozone distro, release manifest and lifecycle-owned deployment | Exact OMOD/provenance and functional readback; rollback uses `deploy-release` for the compatible prior release |

The organizational portal follows all declared touchpoint owners, not a shorter browser
path. TP01 verifies the complete path index and semantic contract. TP02 authenticates an operator by OIDC
authorization code and keeps only an opaque server-side session. TP03 projects
immutable supplied groups and active composites. TP04-TP13 remain the native
application login, closure and enforcement owners. TP14 binds the active
Orthanc client-role projection to the internal authorization service and its
native permission policy. TP15 creates disabled users, sets a
temporary password, joins exact approved groups, reads back and only then
enables. TP16 stores a saved combination as a named list of supplied
collections, held as one attribute on the reconciler-owned
`local-access-models` group. It is never a Keycloak group of its own and
carries no client-role mappings: assignment puts the person into each source
collection, so the union is the one the collections already declare. Creating
Keycloak objects at runtime is what previously forced a wildcard group
permission, whose counterbalancing deny denied management of every staff
member. TP17 supplies the confidential client secret from OpenBao. TP18
binds the source-built image, proxy route, runtime inventory, release evidence
and prior-release rollback. TP19 binds the launcher: it filters navigation from
the same projection and never grants or enforces application authorization.

The existing authenticated `/apps` launcher remains the navigation owner. A
person's primary is the Keycloak `sekmet.workplace` value, which must match one
held collection and one declared application workspace. On OIDC callback the
portal hands off to that exact path; later visits to `/apps` show the assigned
primary, department, other authorized desks and application front doors.
Missing, removed or disabled assignments stay visible and fall back to the
launcher. The URL always comes from the current contract, never from user
input. Support jobs land on `/apps` itself without an application grant.

Staff hold collections only through their exact collection groups. The two
protected profiles (`hospital-admin`/`sekmet-50` and `golden-test`/`sekmettest`)
receive the union of the active hospital collections as direct roles and join
no collection group. The launcher therefore treats a protected profile as
holding each active collection whose complete projected role set it holds.

The Cashier Desk collection is a complete cashier on its own. It grants the O3
cashier role and the Odoo Billing Cashier group that the desk acts through.
Billing Cashier alone stays the Odoo back-office role. No cashier account is
created by a release; the first visit to the cashier desk activates the
person's ERP account through Odoo's SSO.

O3 deep links preserve their destination through the existing clinical
location picker. The picker still chooses the shift's native location; the IAM
department does not stamp a visit or dispense record. Odoo uses its native
`res.users.action_id` Home Action from the assigned Odoo desk claim on next SSO
login; the existing Odoo SSO adapter remains the single role and Home Action
convergence owner. SENAITE staff are handed directly to their declared native
samples, worksheets or dashboard URL. An application card still opens that
application's ordinary front door; it is not a substitute for the separately
assigned primary desk.

## Portal process and Keycloak permissions

`platform/sekmet-authority-portal/authority.py` uses only the Python standard
library. It exposes HTML forms and health text; there is no JSON application
API. A CSP-nonce-protected script helps filter role, department and exact-desk
choices; the server independently validates all three. OIDC state, CSRF values and operator claims live in an
in-memory session keyed by a random Secure, HttpOnly, SameSite cookie. A process
restart invalidates portal sessions without affecting Keycloak sessions or
users.

The confidential `sekmet-authority` client enables authorization code and
service-account flows only. Its service account has the three navigation-only
`query-users`, `query-groups` and `query-clients` realm-management roles; reconciliation rejects
`realm-admin` and `manage-users`. Keycloak V2 fine-grained admin permissions
grant an exact, fully enumerated set: `Users` view/manage/reset-password/
manage-group-membership, `view` on the managed root, view and membership
management on the active supplied collection groups, view and manage on the
`local-access-models` branch, `view` on the approved clients, and one negative
permission denying manage, manage-members and manage-membership on the
protected-profiles branch.

No permission grants group scopes by resource type, so none needs a
counterbalancing deny. That matters because Keycloak resolves user management
through the member's group ancestry: a `manage` deny anywhere above a staff
member denies managing that member, and a deny on the managed root therefore
left every account permanently unmanageable. The service account simply never
receives `manage` inside the assignable tree, which is denial enough. The
reconciler prunes every `sekmet-authority-*` permission it no longer declares,
so residue from an earlier revision cannot keep denying what current source
allows.

`sekmet-50` and `sekmettest` are members of their `/sekmet/protected-profiles/*`
group, so the negative permission above makes them unwritable by the service
account at the policy layer; server-side target rejection covers them, every
`service-account-*` identity and protected-profile members as well. The portal
cannot delete users, pick raw roles, edit application ACLs or manage clients and
realms.


## Staff selection and onboarding

The same /authority account forms display application -> admitted staff role
checkboxes, bilingual brief capabilities and explicit cross-application access.
A collection is shown once; multiple choices union their exact native grants.
Each section supports select-all, including a separate saved-combination section.
Native role inheritance and effective privileges remain read-only inventory;
technical/system roles never gain an assignment checkbox. English/Arabic selection
persists through a language cookie and Arabic uses RTL. Employee text and native
identifiers are not translated.

Keycloak creation, temporary-password setup and group assignments occur while
disabled. Existing gender/provider/provider_role_uuid attributes are completed
before exact native role/membership/onboarding readback and enablement. Existing
native login adapters provision application users, providers and classification.
Reassignment disables before mutation and removes stale prescribing attributes;
empty assignment leaves the account disabled. Saved source collections converge
through the existing organization reconciler, failing closed on unavailable
sources. Native runtime qualification remains required for onboarding acceptance.
