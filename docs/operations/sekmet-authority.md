# SEKMET Authority operations

## Safety model

Operate the organization layer; do not edit native application authorization
from the portal. Keycloak owns users, passwords, sessions and group membership.
OpenBao owns secrets. Applications own enforcement. Delayed ordinary
invalidation is accepted; disable the Keycloak login for urgent removal.

The checked-in manifest has status `active` and all forty supplied collections
are assignable. Each grant projects one exact native container name. If a
requested capability has no installed native primitive, omit it: never change
application behavior, invent a privilege or substitute a broad role to satisfy
the collection.

## Read-only manifest commands

Run the SRX static aggregate locally only through the established pre-push
route. The following manifest commands are source inspection, not runtime
verification:

```bash
python3 tools/sekmet-iam.py validate
python3 tools/sekmet-iam.py discover
python3 tools/sekmet-iam.py diff --against /path/to/previous/access-models.json
python3 tools/sekmet-iam.py reconcile --collection doctor
python3 tools/sekmet-iam.py readback
```

`validate` verifies every declared path, inventory source, native-model reference,
collection state, bilingual label, application lifecycle and TP01-TP18 reference.
`discover` emits candidate evidence only. `reconcile` without `--apply` emits a
deterministic `acceptDigest`; it does not mutate Keycloak.

## Identity prerequisite

The `build` and `deploy-release` lifecycles run retained identity
reconciliation after Compose convergence and before deriving or applying the
Authority organization digest. There is no operator step between them.

The canonical realm template owns cold creation. On retained state, where
Keycloak skips realm import, this same reconciler creates or converges the one
`sekmet-authority` confidential client, its OpenBao-owned UUID and secret,
exact native settings and the `Authority Clerk` and `Authority Administrator`
client roles. The wrapper injects the two custody values transiently; the
reconciler writes them only to a mode-0600 temporary JSON payload inside the
Keycloak container and removes it on exit. Never print either value, copy the
payload or pass the secret as a command argument.

A missing or mismatched client is an identity-convergence failure. Do not
create it by hand and do not move client creation into the organization
reconciler.

## Release convergence boundary

Apply is unavailable while the manifest or any selected collection is not
active. During Golden configuration, the default release lifecycle computes
the fresh dry-run digest from its exact detached source, supplies that same
digest to the existing reconciler inside the Authority service and requires
the read-only runtime verifier before the release may report `ready`.

The organization projection remains a distinct owner because it reconciles
groups and fine-grained permissions, not login mapping. Host-side dry-run is a
diagnostic only:

```bash
python3 tools/reconcile-sekmet-authority.py
```

Apply runs inside the existing `sekmet-authority` service network. The wrapper
stages only the exact script, verifier and contract, passes the secret by
environment-variable name and removes the temporary tree even after readback.
There is deliberately no operator mutation recipe: inspect the lifecycle gate
and service logs for diagnosis, then rerun `build` or `deploy-release` after
correcting the source defect. Apply is VPS-only and requires the existing OpenBao-materialized
`KEYCLOAK_ADMIN_SA_CLIENT_SECRET`. It creates or updates the three managed
branches and the forty supplied groups, replaces active supplied-group role
mappings exactly, enables Keycloak V2 admin permissions and reads back the
service account's exact query roles. It aborts if `realm-admin` or
`manage-users` appears. It never changes application-native roles.

Keycloak's native named scope-permission search returns either `200` with an
existing permission or `204` with an empty body when that permission has not
been created yet. The reconciler accepts exactly those two read outcomes;
`204` selects the normal create-and-readback path. Other statuses remain fatal.
Do not replace this native lookup with a parallel permission registry or a
second Authority-owned state store.

Keycloak 26.4's native authorization `PolicyResourceService` returns `201`
after a successful `PUT`, including updates to user policies and scope
permissions. The reconciler therefore accepts exactly `201` for both existing
object update branches. This is distinct from ordinary Keycloak Admin API
updates that return `204`; do not normalize the status globally.

Read back native state afterward. Runtime verification remains VPS-only:

```bash
python3 tools/sekmet-iam.py readback --runtime --scope live
```

The scope is mandatory (`live` is the sole canonical application deployment scope).

Never run realm reconciliation, application services, Maven, frontend builds,
Docker, seeding or runtime verification on the developer machine.

## Native OpenMRS catalogue validation

The module contract is `platform/openmrs-module-sekmet-authority/README.md`.
Static validation is bound into the aggregate as:

```bash
python3 tools/check-sekmet-order-authority.py
```

Maven tests and packaging run only on the VPS through the repository wrapper.
The accepted build must produce exactly one
`sekmet-authority-1.0.0.0.4-SNAPSHOT.omod`; the generic OMOD verifier rejects a
reactor result that omits it. After activation, read back all of the following:

1. module `sekmet-authority` is started at the release-built version;
2. the startup log contains one `SEKMET_AUTHORITY_CATALOGUE=PASS` marker; its
   runtime-computed digest identifies the packaged CSV and is not an IAM hash
   ledger or publication dependency;
3. the six removed `SEKMET: Place ...` privileges are absent;
4. Doctor, Nurse, Registration Clerk and Pharmacist have the exact UUID,
   direct-parent and direct-privilege sets from the bundled late CSV;
5. their effective closure excludes `Privilege Level: High`, `Privilege Level:
   Full` and `System Developer`;
6. Doctor has native `Add Orders` and Nurse does not; Doctor holds the
   order-basket `Get ChargeItemDefinition` and `Get InventoryItem` reads and
   `View OrderTemplates` but not `Get Invoice`, `Get ERP objects` or
   `Manage OrderTemplates`;
7. Pharmacist has no `Inventory Dispensing` inheritance and retains only the
   required native MedicationDispense create, substitute and edit tasks, plus
   the Dispensing price and stock reads;
8. Hospital Administrator has no `Stock Administrator` inheritance or Billing
   mutation privilege, while its four narrow ERP/FHIR read privileges remain;
9. `tools/verify-sekmet-access-profiles.sh --scope live` matches the complete
   candidate catalogue against database closure for both managed identities.

The validator grants and repairs nothing. If it does not start, fix source
ordering or role-catalogue drift and form a new exact release. Never hand-edit
OpenMRS metadata to make it pass. Follow
`docs/architecture/srx-openmrs-module-standard.md` for module lifecycle rules.

## Clerk operations

The thin portal exposes only these workflows:

1. create a disabled Keycloak user;
2. set a temporary password and Keycloak required actions;
3. select approved supplied collections or saved combinations, the employee's
   department and one exact primary desk;
4. read back identity, group membership, effective client roles, department,
   workplace and any native provider prerequisite;
5. enable the user only after readback succeeds;
6. edit the employee's name/email, department, workplace and collections;
   reset password, disable login, or archive a saved combination.

Creation, enablement and reassignment are one transition. The account is
disabled for the whole mutation window, and any failure strips its managed
membership and leaves it disabled, so a half-assigned account cannot survive
the request that made it.

There is no delete, raw role picker, realm administration, application ACL
editor or browser-held admin token. Protected users and profiles are filtered
server-side — and both managed profiles are members of the protected branch, so
Keycloak policy refuses to write them even if the portal check were bypassed.
Failure presents one actionable error with a correlation identifier.
Hospital IT Clerk enters independently for ordinary staff work, but cannot
change itself, privileged management/administrator accounts or protected
identities, and cannot assign administrator-tier collections or author saved
combinations. Hospital IT Administrator handles those privileged ordinary
assignments. Launcher-only support employees can log in to `/apps` with a named
department and no native application grant. Human Resources Support instead
holds the five existing Odoo HR administrator groups and lands on Odoo's
Employees action; assigning or removing it uses the same Authority transition
and next-login native Odoo group replacement as other ERP jobs.

The portal lives under `/authority/` on the existing
`SEKMET_PORTAL_HOSTNAME`; it does not add a hostname. `/healthz` is internal.
Required inputs are `KEYCLOAK_INTERNAL_URL`, `KEYCLOAK_PUBLIC_URL`,
`SEKMET_AUTHORITY_PUBLIC_URL`,
`SEKMET_AUTHORITY_CLIENT_ID` and
`SEKMET_AUTHORITY_CLIENT_SECRET`. The secret and UUID are generated by the
existing OpenBao contract and appear only in the transient mode-0600
materialization. A restart intentionally logs operators out because sessions
are process-local and non-durable.

### Delegated audit verification

The Keycloak image contains the source-built `sekmet-audit-jpa` event-store
provider. The Authority portal signs only Admin REST writes with its existing
confidential-client secret. The human operator's verified Keycloak subject
stays in the process-local session; one transition correlation is created for
each authorized POST. Keycloak keeps
the service account as the API actor and adds the human and correlation to the
same native Admin Event. A missing, expired, forged or replayed assertion
refuses the write. Do not send this header from a browser, copy the client
secret into a shell, or treat portal HTTP logs as the durable audit record.

After an exact ready release, use a real ordinary IAM operator and both
protected human profiles in separate fresh browser sessions. Make disposable
ordinary-account create, role-change, disable and password-reset transitions.
On `/authority/`, read the recent native activity rows: the human operator
name/ID, correlation, API service account, action and target must agree. A
multi-write transition and its compensation retain one correlation while
individual event IDs differ. Password operations must show no request
representation. Disabled or role-revoked operators, protected targets and
missing/forged/replayed assertions must fail without an unattributed committed
event. Do not use `sekmettest` as the customer acceptance persona.

The default release readback reports
`SEKMET_DELEGATED_AUDIT_READBACK=PASS events=<n>` from the existing Keycloak
Admin Event store. `events=0` on a fresh realm verifies only query shape, not
human attribution. After a real portal mutation, rerun the same exact release
through `deploy-release <release-id>`; its retained-state readback must see at
least one valid delegated event and reject any later Authority event lacking
attribution. The 30-day realm retention and Keycloak database backup preserve
the native row. A previous release does not retroactively enrich its events.

The portal uses `KEYCLOAK_INTERNAL_URL` only for server-to-server token and
admin calls. Browser authorization redirects use `KEYCLOAK_PUBLIC_URL`; an
internal Compose hostname is never emitted to the browser.

Static source acceptance runs `python3 tools/check-sekmet-authority-portal.py`
inside the aggregate. The normal release lifecycle stages and runs
`tools/verify-sekmet-authority.py` inside the Authority service with its
OpenBao-materialized service-account secret, in its own
`authority-organization-readback` gate after `managed-profile-reconciliation`:
the verifier resolves a role through an ordinary user, and on an empty realm
the managed profiles are the first ones. A direct host invocation is not a
supported post-ready command. The read-only verifier requires forty supplied groups, all forty assignable,
the confidential service-account client, three managed
branches and the health evidence marker. Then use real Keycloak operator and
ordinary-user accounts to prove create-disabled/readback/enable, reset,
disable, local-model composition, raw-role rejection and protected-user
rejection. HTTP success or container health alone is insufficient.

## Staff report a missing, dead or unavailable card

On sign-in, the launcher validates the person's stored exact primary desk and
hands them to that declared screen. `/apps` remains available to show their
department, primary, other held workplaces and one card per authorized
application. It filters navigation only: it holds no allow-list and grants
nothing, so a card is never the place to fix access.

Read the symptom before touching anything.

- **"No workplace assigned"** — check both the employee's held job collections
  and `sekmet.workplace`; one can be present while the other is missing. Assign
  an eligible exact desk in the portal. A support job's desk is `/apps` itself.
- **"Assigned workplace unavailable"** — the saved desk is no longer held,
  admitted or enabled. The launcher retains it visibly rather than silently
  choosing another; correct the role or primary desk in the portal.
- **A card the person should have is absent** — their collections do not grant
  that application. Check the collection-to-application table in the
  architecture ownership map, then assign the collection that grants it. Do
  not add a card.
- **A card is shown unavailable** — the application is disabled in this
  deployment, normally Orthanc under `ENABLE_ORTHANC=false`. The grant is
  intact and the card returns when the application is enabled. This state is
  deliberate: hiding it would make a granted workplace indistinguishable from
  one never granted.
- **Every card is absent for everyone** — the portal cannot resolve claims.
  Check the portal session and the Keycloak client mapping, not the branding
  template.
- **A card opens the wrong host** — the hostname environment the portal
  receives disagrees with the proxy. Compare
  `deploy/compose/docker-compose-authority-sso.yml` against
  `docker-compose-proxy.yml`; the portal builds hrefs from its own
  environment.

The launcher never decides authorization, so never repair one by editing the
branding template or adding a card to the registry without the grant behind
it. A card that appears without its grant is a link to a refusal.

## Missing native role or projection

Do not skip it and do not modify application behavior to manufacture it. Omit
the unavailable capability, reject reconciliation or login, and update the
inventory and touchpoint row. Repair only a verified projection/adapter defect,
then compare native effective state. For OpenMRS, verify inherited role and
privilege closure; for Odoo, groups, implied groups, ACLs and rules; for
SENAITE, rolemaps and workflow guards; for Superset, permission-view and
resource closure.

SENAITE authorization is the assembled Plone/SENAITE registry, not only the
two product rolemaps. Capture the exact active release with the read-only
native verifier and keep the TSV outside the worktree:

The probe first verifies both managed profiles, so it needs their canonical
SENAITE roles, and both profiles must already have signed in (the release
lifecycle's `managed-profile-sso-signin` does that):

```bash
source tools/sekmet-access-profiles.sh
export SEKMET_SENAITE_EXPECTED_ROLES="$(for profile in golden-test hospital-admin; do
  username="$(sekmet_profile_username "$profile")"
  sekmet_profile_roles "$profile" true \
    | awk -F'|' -v u="$username" '$1=="sekmet-laboratory" { print u "\t" $2 }'
done)"
bash deploy/srx-compose.sh exec -T \
  -e SEKMET_SENAITE_EXPECTED_ROLES -e SEKMET_SENAITE_EMIT_INVENTORY=true \
  senaite bin/instance run /dev/stdin \
  < tools/verify-sekmet-access-senaite.py \
  | awk -F '\t' '$1=="ROLE" || $1=="PERMISSION" || $1=="GRANT"' \
  > /tmp/srx-his-senaite-native.tsv
```

The other three catalogues come from read-only queries of the native tables,
in the row formats `tools/sekmet-iam.py` parses. Each is shown here in full
so the refresh can be repeated from a new release (HIS-0020 D217):

```bash
my() { bash deploy/srx-compose.sh exec -T mysql sh -c \
  'mariadb -uroot -p"$MYSQL_ROOT_PASSWORD" -N -B openmrs'; }
pg() { bash deploy/srx-compose.sh exec -T postgresql \
  psql -U postgres -At -F "$(printf '\t')" -v ON_ERROR_STOP=1 -d "$1"; }

my > /tmp/srx-his-openmrs-native.tsv <<'SQL'
select 'ROLE', role, uuid from role;
select 'PRIV', privilege from privilege;
select 'INHERIT', child_role, parent_role from role_role;
select 'GRANT', role, privilege from role_privilege;
select 'PROVIDER_ROLE', name, uuid, retired+0 from provider_role;
SQL

pg odoo > /tmp/srx-his-odoo-native.tsv <<'SQL'
create temp view x as select model, res_id, module||'.'||name as xid from ir_model_data;
select 'GROUP', (select xid from x where model='res.groups' and res_id=g.id),
  coalesce((select c.name->>'en_US' from ir_module_category c where c.id=g.category_id)||' / ','')||(g.name->>'en_US') from res_groups g;
select 'IMPLIED', (select xid from x where model='res.groups' and res_id=gid), (select xid from x where model='res.groups' and res_id=hid) from res_groups_implied_rel;
select 'ACL', (select xid from x where model='ir.model.access' and res_id=a.id), a.name, m.model,
  coalesce((select xid from x where model='res.groups' and res_id=a.group_id),'GLOBAL'),
  a.perm_read::int||''||a.perm_write::int||a.perm_create::int||a.perm_unlink::int, a.active::int
  from ir_model_access a join ir_model m on m.id=a.model_id;
select 'RULE', (select xid from x where model='ir.rule' and res_id=r.id), r.name, m.model,
  coalesce((select string_agg((select xid from x where model='res.groups' and res_id=gr.group_id), ',' order by 1) from rule_group_rel gr where gr.rule_group_id=r.id),'GLOBAL'),
  replace(replace(coalesce(r.domain_force,''),E'\n',' '),E'\t',' '),
  r.perm_read::int||''||r.perm_write::int||r.perm_create::int||r.perm_unlink::int, r.active::int
  from ir_rule r join ir_model m on m.id=r.model_id;
select 'GATE','menu',(select xid from x where model='ir.ui.menu' and res_id=menu_id),(select xid from x where model='res.groups' and res_id=gid) from ir_ui_menu_group_rel;
select 'GATE','window-action',(select xid from x where model='ir.actions.act_window' and res_id=act_id),(select xid from x where model='res.groups' and res_id=gid) from ir_act_window_group_rel;
select 'GATE','server-action',(select xid from x where model='ir.actions.server' and res_id=act_id),(select xid from x where model='res.groups' and res_id=gid) from ir_act_server_group_rel;
select 'GATE','view',(select xid from x where model='ir.ui.view' and res_id=view_id),(select xid from x where model='res.groups' and res_id=group_id) from ir_ui_view_group_rel;
SQL
sed -i '/^CREATE VIEW$/d' /tmp/srx-his-odoo-native.tsv

pg superset > /tmp/srx-his-superset-native.tsv <<'SQL'
select 'ROLE', name from ab_role;
select 'PERMISSION_VIEW', r.name, p.name, v.name from ab_permission_view_role pvr
  join ab_role r on r.id=pvr.role_id join ab_permission_view pv on pv.id=pvr.permission_view_id
  join ab_permission p on p.id=pv.permission_id join ab_view_menu v on v.id=pv.view_menu_id;
select 'DATABASE', id, database_name from dbs;
select 'DATASET', id, table_name from tables;
select 'DASHBOARD_ROLE', dashboard_id, role_id from dashboard_roles;
select 'RLS', id, rls_filter_id, role_id from rls_filter_roles;
SQL
```

Pass the four files as `--openmrs-tsv`, `--odoo-tsv`, `--senaite-tsv` and
`--superset-tsv` to `tools/sekmet-iam.py refresh-native-catalogues` with the
exact `--release-id`, `--source-revision` and `--captured-at`; add `--write`
only after the candidate-only run's counts are explained. The compiler retains the
source rolemaps, workflow guards, acquisition and SRX overrides as provenance,
but the runtime role-permission map owns the catalogue used for equality. A
runtime difference is fixed in the catalogue/compiler when native behavior is
correct; application permissions are never changed to satisfy captured data.

## Adding or upgrading an application module

Do not merge an assembly change first and inventory its authorization later.
In the same task:

1. add or update the module only through its canonical OpenMRS OMOD, O3 MFE,
   SENAITE distribution or enabled Odoo-addon assembly;
2. classify its exact module ID in
   `contracts/sekmet-iam/module-specialties.json` as either specialty-bearing or
   native-delegated;
3. if specialty-bearing, list every native access model it contributes or
   organizes and every affected TP01-TP18 propagation touchpoint;
4. update the owning application's inventory and root manifest path index;
5. update collections only after the native model and exact projection are
   proved; omit any capability absent from the installed application;
6. update the module's own source, lifecycle, security, upgrade, rollback and
   test documentation at least to the standard required by HIS-0014 D6.

The aggregate rejects an undeclared future module, a stale module declaration,
an unclassified native role, duplicate model ownership, a cross-application
model reference, or an O3 module claiming authorization. Do not weaken the
failure into a delegated declaration when the module actually adds roles,
privileges, menus or workflow authority.

## Rollback

Rollback operates at the owning layer:

- restore the prior complete Git revision of the manifest and Keycloak composites;
- disable an incomplete user and remove its new memberships;
- remove a saved combination, which is a named list of supplied collections on
  the `local-access-models` group and never a Keycloak group of its own, so
  nothing can be left behind holding role mappings;
- restore the prior native adapter/Initializer state through a release;
- select the prior compatible complete release through `deploy-release`, which
  performs activation, convergence and readback as one lifecycle.

Never hand-edit an application to disguise a manifest failure.

## Build and deployment serialization

IAM source changes share one semantic manifest and must preserve its one-owner
inventory boundaries. Git provides the only content-integrity identity; there
is no IAM hash refresh task or parent-hash cascade.

Before any IAM-affecting VPS build or deployment:

1. fetch current accepted `main` in the clean VPS source;
2. inspect detached build jobs and deployment processes;
3. prove no other build/deployment owns the lane;
4. if another authorized deployment is active, wait for its owner;
5. update the owning inventory and manifest path index in the same source task,
   then require the complete static aggregate to pass;
6. build the bounded requested candidate through the default
   `deploy/srx-compose.sh build` lifecycle, or use `deploy-release` for an
   already formed compatible candidate;
7. require that one lifecycle to activate, conditionally converge, apply the
   exact Authority digest, restart proxy and prove exact release provenance and
   functional readback before `ready`.

Source promotion does not build or activate IAM. A release is not accepted by
module start, container health or successful login alone; exact native-role and
effective-closure readback remains mandatory.

## Secret handling

The service consumes only the OpenBao-materialized OIDC/service-account
credential variables from mode-0600 `/run/srx-his/secrets/application.env`.
Do not track values, print them, add a fallback environment file or grant
`realm-admin`/`manage-realm`. The service account receives only the tested
Keycloak permissions required for users and approved groups.

## Upgrade and diagnostics

An upgrade changes the manifest first, announces a fresh reconciliation digest
and applies only that digest. Adding a native application role does not require
portal code: update its inventory, collection and touchpoint ledger, keep the
collection planned, then activate it only with adapter and runtime readback.

For failures, inspect the portal's structured HTTP event log, Keycloak admin
events, the user's enabled/required-action/group readback and the relevant
native adapter. Do not print access tokens, passwords or client secrets. A
failed create is expected to leave a disabled user for deliberate review. A
missing group, client role or fine-grained permission is repaired in Keycloak
source/reconciliation; it is never bypassed with a broad realm role.


## HIS-0025 account creation and role selection

Open https://sekmet.example.org/authority/ as an authorized hospital operator.
Choose Create login; enter username, employee names, email and a temporary
password of at least 12 characters. Select the hospital department, one or more
staff job checkboxes and an exact primary workplace. Read the brief capabilities
and all listed applications before
using section select-all: it selects every admitted role in that section. Saved
combinations are listed separately. Native technical role inheritance is shown
only in the read-only inventory on Access models.

The English/العربية links retain language choice; Arabic forms use RTL. Form
errors preserve nonsecret identity, role, department and workplace choices;
the temporary password must be re-entered. Creation verifies a disabled
account's exact roles, memberships, department, desk and native onboarding
attributes before enabling. The employee must change the temporary password at
first login. Application onboarding completes through each existing native SSO
adapter; the prescribing classification uses the existing OpenMRS ProviderRole.
If readback fails the account remains disabled. Role replacement follows the
same verification; an empty selection leaves the account disabled. Changes
converge on the next application login. Password reset uses a temporary password.
Never treat mocked tests or inventory capture as native application acceptance.
