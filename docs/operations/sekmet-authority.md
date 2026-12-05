# SEKMET Authority operations

## Safety model

Operate the organization layer; do not edit native application authorization
from the portal. Keycloak owns users, passwords, sessions, and group
membership. OpenBao owns deployment secrets. Applications own enforcement.
Delayed ordinary invalidation is accepted; disable the Keycloak login for
urgent removal.

The checked-in manifest has status `active` and all forty supplied collections
are assignable. Each grant projects one exact native container name. If a
requested capability has no installed native primitive, omit it: never change
application behavior, invent a privilege, or substitute a broad role to satisfy
the collection.

## Read-only manifest commands

The following manifest commands perform static source inspection (no running
stack required):

```bash
python3 tools/sekmet-iam.py validate
python3 tools/sekmet-iam.py discover
python3 tools/sekmet-iam.py diff --against /path/to/previous/access-models.json
python3 tools/sekmet-iam.py reconcile --collection doctor
python3 tools/sekmet-iam.py readback
```

`validate` verifies every declared path, inventory source, native-model
reference, collection state, bilingual label, application lifecycle, and
`TP01-TP19` touchpoint reference. `discover` emits candidate evidence only.
`reconcile` without `--apply` emits a deterministic `acceptDigest`; it does not
mutate Keycloak.

## Identity prerequisite

The `build` and `deploy-release` lifecycles run retained identity
reconciliation after Compose convergence and before deriving or applying the
Authority organization digest. There is no operator step between them.

The canonical realm template owns cold creation. On retained state, where
Keycloak skips realm import, this same reconciler creates or converges the one
`sekmet-authority` confidential client, its OpenBao-owned UUID and secret,
exact native settings, and the `Authority Clerk` and `Authority Administrator`
client roles. The wrapper injects the two custody values transiently; the
reconciler writes them only to a mode-`0600` temporary JSON payload inside the
Keycloak container and removes it on exit. Never print either value, copy the
payload, or pass the secret as a command argument.

A missing or mismatched client is an identity-convergence failure. Do not
create it by hand and do not move client creation into the organization
reconciler.

## Release convergence boundary

Apply is unavailable while the manifest or any selected collection is not
active. The default release lifecycle computes the fresh dry-run digest from
its exact detached source, supplies that same digest to the reconciler inside
the Authority service, and requires the read-only runtime verifier before the
release may report `ready`.

The organization projection remains a distinct owner because it reconciles
groups and fine-grained permissions, not login mapping. Host-side dry-run is a
diagnostic only:

```bash
python3 tools/reconcile-sekmet-authority.py
```

Apply runs inside the `sekmet-authority` service network. The wrapper stages
only the exact script, verifier, and contract, passes the secret by
environment-variable name, and removes the temporary tree after readback.
There is deliberately no manual mutation recipe: inspect the lifecycle gate and
service logs for diagnosis, then rerun `build` or `deploy-release` after
correcting the source defect. Apply requires the OpenBao-materialized
`KEYCLOAK_ADMIN_SA_CLIENT_SECRET`. It creates or updates the three managed
branches and the forty supplied groups, replaces active supplied-group role
mappings exactly, enables Keycloak V2 admin permissions, and reads back the
service account's exact query roles. It aborts if `realm-admin` or
`manage-users` appears, and never changes application-native roles.

Keycloak's native named scope-permission search returns either `200` with an
existing permission or `204` with an empty body when that permission has not
been created yet. The reconciler accepts exactly those two read outcomes; `204`
selects the normal create-and-readback path. Other statuses remain fatal. Do
not replace this native lookup with a parallel permission registry or a second
Authority-owned state store.

Keycloak 26.4's native authorization `PolicyResourceService` returns `201`
after a successful `PUT`, including updates to user policies and scope
permissions. The reconciler therefore accepts exactly `201` for both existing
object update branches. This is distinct from ordinary Keycloak Admin API
updates that return `204`; do not normalize the status globally.

Read back native state against the running stack:

```bash
python3 tools/sekmet-iam.py readback --runtime --scope live
```

## Native OpenMRS catalogue validation

The module contract is `platform/openmrs-module-sekmet-authority/README.md`.
Static validation runs in CI via:

```bash
python3 tools/check-sekmet-order-authority.py
```

The build must produce exactly one `sekmet-authority-1.0.0.0.10-SNAPSHOT.omod`;
the generic OMOD verifier rejects a reactor result that omits it. After
activation, verify all of the following:

1. module `sekmet-authority` is started at the release-built version;
2. the startup log contains one `SEKMET_AUTHORITY_CATALOGUE=PASS` marker
   identifying the packaged CSV digest;
3. legacy custom order-placement privileges are absent;
4. Doctor, Nurse, Registration Clerk, and Pharmacist have the exact UUID,
   direct-parent, and direct-privilege sets from the bundled CSV;
5. their effective closure excludes `Privilege Level: High`, `Privilege Level:
   Full`, and `System Developer`;
6. Doctor has native `Add Orders` and Nurse does not; Doctor holds the
   order-basket `Get ChargeItemDefinition` and `Get InventoryItem` reads and
   `View OrderTemplates`, but not `Get Invoice`, `Get ERP objects`, or
   `Manage OrderTemplates`;
7. Pharmacist has no `Inventory Dispensing` inheritance and retains only the
   required native MedicationDispense create, substitute, and edit tasks, plus
   the Dispensing price and stock reads;
8. Hospital Administrator has no `Stock Administrator` inheritance or Billing
   mutation privilege, while its four narrow ERP/FHIR read privileges remain;
9. `tools/verify-sekmet-access-profiles.sh --scope live` matches the complete
   candidate catalogue against database closure for both managed identities.

The validator grants and repairs nothing. If it does not start, fix source
ordering or role-catalogue drift and form a new exact release. Never hand-edit
OpenMRS metadata to make it pass. Follow
[SRX OpenMRS module standard](../architecture/srx-openmrs-module-standard.md)
for module lifecycle rules.

## Clerk operations

The thin portal exposes only these workflows:

1. create a disabled Keycloak user;
2. set a temporary password and Keycloak required actions;
3. select approved supplied collections or saved combinations, the employee's
   department, and one exact primary desk;
4. read back identity, group membership, effective client roles, department,
   workplace, and any native provider prerequisite;
5. enable the user only after readback succeeds;
6. edit the employee's name/email, department, workplace, and collections;
   reset password, disable login, or archive a saved combination.

Creation, enablement, and reassignment are one transition. The account is
disabled for the whole mutation window, and any failure strips its managed
membership and leaves it disabled, so a half-assigned account cannot survive
the request that made it.

There is no delete, raw role picker, realm administration, application ACL
editor, or browser-held admin token. Protected users and profiles are filtered
server-side — and both managed profiles are members of the protected branch, so
Keycloak policy refuses to write them even if the portal check were bypassed.
Failure presents one actionable error with a correlation identifier.
Hospital IT Clerk enters independently for ordinary staff work, but cannot
change itself, privileged management/administrator accounts, or protected
identities, and cannot assign administrator-tier collections or author saved
combinations. Hospital IT Administrator handles those privileged ordinary
assignments. Launcher-only support employees can log in to `/apps` with a named
department and no native application grant. Human Resources Support holds the
five existing Odoo HR administrator groups and lands on Odoo's Employees
action; assigning or removing it uses the same Authority transition and
next-login native Odoo group replacement as other ERP jobs.

The portal lives under `/authority/` on `SEKMET_PORTAL_HOSTNAME`; it does not
add a hostname. `/healthz` is internal. Required inputs are
`KEYCLOAK_INTERNAL_URL`, `KEYCLOAK_PUBLIC_URL`, `SEKMET_AUTHORITY_PUBLIC_URL`,
`SEKMET_AUTHORITY_CLIENT_ID`, and `SEKMET_AUTHORITY_CLIENT_SECRET`. The secret
and UUID are generated by OpenBao and appear only in the transient mode-`0600`
materialization. A restart intentionally logs operators out because sessions
are process-local and non-durable.

### Account creation and role selection

Open `https://<portal-hostname>/authority/` as an authorized hospital operator.
Choose **Create login**; enter username, employee names, email, and a temporary
password of at least 12 characters. Select the hospital department, one or more
staff job checkboxes, and an exact primary workplace. Review the capabilities
and listed applications before using section select-all (which selects every
admitted role in that section). Saved combinations are listed separately.
Native technical role inheritance is shown only in the read-only inventory on
**Access models**.

The English/العربية links retain language choice; Arabic forms use RTL. Form
errors preserve non-secret identity, role, department, and workplace choices;
the temporary password must be re-entered. Creation verifies a disabled
account's exact roles, memberships, department, desk, and native onboarding
attributes before enabling. The employee must change the temporary password at
first login. Application onboarding completes through each existing native SSO
adapter; the prescribing classification uses the native OpenMRS `ProviderRole`.
If readback fails, the account remains disabled. Role replacement follows the
same verification; an empty selection leaves the account disabled. Changes
converge on the next application login.

### Delegated audit verification

The Keycloak image contains the source-built `sekmet-audit-jpa` event-store
provider. The Authority portal signs Admin REST writes with its confidential
client secret. The human operator's verified Keycloak subject stays in the
process-local session; one transition correlation is created for each
authorized `POST`. Keycloak keeps the service account as the API actor and
adds the human operator and correlation to the same native Admin Event. A
missing, expired, forged, or replayed assertion refuses the write. Do not send
this header from a browser, copy the client secret into a shell, or treat
portal HTTP logs as the durable audit record.

Verify delegated audit behavior against a ready release using an ordinary IAM
operator and disposable accounts: create, role-change, disable, and
password-reset transitions must record matching human operator name/ID,
correlation, API service account, action, and target on `/authority/`. A
multi-write transition and its compensation retain one correlation while
individual event IDs differ. Password operations must show no request
representation. Disabled or role-revoked operators, protected targets, and
missing/forged/replayed assertions must fail without an unattributed committed
event.

The default release readback reports
`SEKMET_DELEGATED_AUDIT_READBACK=PASS events=<n>` from the Keycloak Admin Event
store. `events=0` on a fresh realm verifies query shape only; after real portal
mutations, subsequent `deploy-release` readbacks verify valid human attribution
on retained Authority events. The 30-day realm retention and Keycloak database
backup preserve the native rows.

The portal uses `KEYCLOAK_INTERNAL_URL` only for server-to-server token and
admin calls. Browser authorization redirects use `KEYCLOAK_PUBLIC_URL`; an
internal Compose hostname is never emitted to the browser.

Static validation runs `python3 tools/check-sekmet-authority-portal.py` inside
`tools/run-static-ci.py`. The release lifecycle stages and runs
`tools/verify-sekmet-authority.py` inside the Authority service in its
`authority-organization-readback` gate after `managed-profile-reconciliation`,
requiring forty supplied groups, all forty assignable, the confidential
service-account client, three managed branches, and the health evidence marker.

## Staff report a missing, dead, or unavailable card

On sign-in, the launcher validates the person's stored exact primary desk and
hands them to that declared screen. `/apps` remains available to show their
department, primary workplace, other held workplaces, and one card per
authorized application. It filters navigation only: it holds no allow-list and
grants nothing, so a card is never the place to fix access.

Read the symptom before touching anything:

- **"No workplace assigned"** — check both the employee's held job collections
  and `sekmet.workplace`; one can be present while the other is missing. Assign
  an eligible exact desk in the portal. A support job's desk is `/apps` itself.
- **"Assigned workplace unavailable"** — the saved desk is no longer held,
  admitted, or enabled. The launcher retains it visibly rather than silently
  choosing another; correct the role or primary desk in the portal.
- **A card the person should have is absent** — their collections do not grant
  that application. Check the collection-to-application mapping and assign the
  collection that grants it. Do not add a card manually.
- **A card is shown unavailable** — the application is disabled in this
  deployment, normally Orthanc under `ENABLE_ORTHANC=false`. The grant is
  intact and the card returns when the application is enabled.
- **Every card is absent for everyone** — the portal cannot resolve claims.
  Check the portal session and the Keycloak client mapping, not the branding
  template.
- **A card opens the wrong host** — the hostname environment the portal
  receives disagrees with the proxy. Compare
  `deploy/compose/docker-compose-authority-sso.yml` against
  `deploy/compose/docker-compose-proxy.yml`; the portal builds hrefs from its
  own environment.

## Missing native role or projection

Do not skip a missing native role and do not modify application behavior to
manufacture it. Omit the unavailable capability, reject reconciliation or login,
and update the inventory and touchpoint row. Repair only a verified
projection/adapter defect, then compare native effective state: for OpenMRS,
inherited role and privilege closure; for Odoo, groups, implied groups, ACLs,
and rules; for SENAITE, rolemaps and workflow guards; for Superset,
permission-view and resource closure.

### Refreshing native role catalogues from a ready release

SENAITE authorization is the assembled Plone/SENAITE registry, not only the
two product rolemaps. Capture all four native catalogues from a ready release
(after `managed-profile-sso-signin` has completed) into temporary files outside
the worktree:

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

Pass the four files as `--openmrs-tsv`, `--odoo-tsv`, `--senaite-tsv`, and
`--superset-tsv` to `tools/sekmet-iam.py refresh-native-catalogues` with the
exact `--release-id`, `--source-revision`, and `--captured-at`; add `--write`
only after the candidate-only run's counts are verified. A runtime difference
is fixed in the catalogue/compiler when native behavior is correct; application
permissions are never altered to match stale captured data.

## Adding or upgrading an application module

When adding or upgrading a module, update its authorization inventory in the
same change:

1. add or update the module only through its canonical OpenMRS OMOD, O3 MFE,
   SENAITE distribution, or enabled Odoo-addon assembly;
2. classify its exact module ID in
   `contracts/sekmet-iam/module-specialties.json` as either specialty-bearing
   or native-delegated;
3. if specialty-bearing, list every native access model it contributes or
   organizes and every affected `TP01-TP19` propagation touchpoint;
4. update the owning application's inventory and root manifest path index;
5. update collections only after the native model and exact projection are
   verified; omit any capability absent from the installed application;
6. update the module's source, lifecycle, security, upgrade, rollback, and test
   documentation per [SRX OpenMRS module standard](../architecture/srx-openmrs-module-standard.md).

Static CI (`python3 tools/run-static-ci.py`) rejects undeclared modules, stale
module declarations, unclassified native roles, duplicate model ownership,
cross-application model references, or O3 modules claiming backend
authorization.

## Rollback

Rollback operates at the owning layer:

- restore the prior complete Git revision of the manifest and Keycloak
  composites;
- disable an incomplete user and remove its new memberships;
- remove a saved combination (a named list of supplied collections on the
  `local-access-models` group, never a separate Keycloak group);
- restore the prior native adapter/Initializer state through a release;
- select the prior compatible complete release through `deploy-release`, which
  performs activation, convergence, and readback as one lifecycle.

Never hand-edit an application to disguise a manifest failure.

## Secret handling and diagnostics

The Authority service consumes only OpenBao-materialized OIDC/service-account
credentials from mode-`0600` `/run/srx-his/secrets/application.env`. Do not
track values, print them, add a fallback environment file, or grant
`realm-admin`/`manage-realm`.

For failures, inspect the portal's structured HTTP event log, Keycloak admin
events, the user's enabled/required-action/group readback, and the relevant
native adapter. Do not print access tokens, passwords, or client secrets. A
failed create leaves a disabled user for deliberate review. Repair a missing
group, client role, or fine-grained permission in Keycloak source and
reconciliation; never bypass it with a broad realm role.
