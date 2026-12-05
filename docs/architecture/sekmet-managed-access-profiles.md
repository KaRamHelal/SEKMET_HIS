# SEKMET managed access profiles

> **Derived inventory, not an assignment authority.** The only managed-account
> assignment owner is `tools/seed-sekmet-user.sh`, consuming
> `tools/sekmet-access-profiles.sh`. Native application sources remain the
> authority for what each assigned role means. Regenerate this ledger with
> `python3 tools/render-sekmet-access-ledger.py --write` and verify it with
> `python3 tools/check-sekmet-access-profiles.py`.

## Profile boundary

`sekmettest` (`golden-test`) is the maximum technical diagnostic
identity. `sekmet-50` (`hospital-admin`) administers hospital operations but
does not administer deployments, Keycloak/local identities, modules, global
properties, schedulers, SQL Lab, databases or technical security roles.

Orthanc is enabled by default. `sekmettest` receives native PACS `Admin`
in addition to the ordinary PACS staff roles; `sekmet-50` receives the union
of ordinary PACS staff roles (`Clinical Image Viewer`, `PACS Administrator`,
and `Radiology Technician`). The ordinary radiology collection projects native
`Radiology Technician`.

### Keycloak direct client roles: golden-test

- `sekmet-analytics|Admin`
- `sekmet-analytics|Hospital Analytics Author`
- `sekmet-analytics|Hospital Analytics Viewer`
- `sekmet-authority|Authority Administrator`
- `sekmet-authority|Authority Clerk`
- `sekmet-clinical|Hospital Administrator`
- `sekmet-clinical|Organizational: Billing Cashier`
- `sekmet-clinical|Organizational: Doctor`
- `sekmet-clinical|Organizational: Nurse`
- `sekmet-clinical|Organizational: Pharmacist`
- `sekmet-clinical|Organizational: Radiologist`
- `sekmet-clinical|Organizational: Radiology Scheduler`
- `sekmet-clinical|Organizational: Registration Clerk`
- `sekmet-clinical|Organizational: Ward Admitting Clerk`
- `sekmet-clinical|Prescribing Clinician`
- `sekmet-clinical|System Developer`
- `sekmet-erp|Administration / Settings`
- `sekmet-erp|Attendances / Administrator`
- `sekmet-erp|Billing Cashier`
- `sekmet-erp|Credit Control / Manager`
- `sekmet-erp|Employees / Administrator`
- `sekmet-erp|Expenses / Administrator`
- `sekmet-erp|Finance Officer`
- `sekmet-erp|Financial Risk / Manager`
- `sekmet-erp|General Manager Approver`
- `sekmet-erp|Inventory / Administrator`
- `sekmet-erp|Inventory Manager`
- `sekmet-erp|Invoicing / Billing`
- `sekmet-erp|Pharmacist`
- `sekmet-erp|Procurement Officer`
- `sekmet-erp|Purchase / Administrator`
- `sekmet-erp|Recruitment / Administrator`
- `sekmet-erp|Sales / Administrator`
- `sekmet-erp|Storekeeper`
- `sekmet-erp|Time Off / Administrator`
- `sekmet-laboratory|Analyst`
- `sekmet-laboratory|LabClerk`
- `sekmet-laboratory|LabManager`
- `sekmet-laboratory|Manager`
- `sekmet-pacs|Admin`
- `sekmet-pacs|Clinical Image Viewer`
- `sekmet-pacs|PACS Administrator`
- `sekmet-pacs|Radiology Technician`

### Keycloak direct client roles: hospital-admin

- `sekmet-analytics|Hospital Analytics Author`
- `sekmet-analytics|Hospital Analytics Viewer`
- `sekmet-authority|Authority Administrator`
- `sekmet-authority|Authority Clerk`
- `sekmet-clinical|Hospital Administrator`
- `sekmet-clinical|Organizational: Billing Cashier`
- `sekmet-clinical|Organizational: Doctor`
- `sekmet-clinical|Organizational: Nurse`
- `sekmet-clinical|Organizational: Pharmacist`
- `sekmet-clinical|Organizational: Radiologist`
- `sekmet-clinical|Organizational: Radiology Scheduler`
- `sekmet-clinical|Organizational: Registration Clerk`
- `sekmet-clinical|Organizational: Ward Admitting Clerk`
- `sekmet-clinical|Prescribing Clinician`
- `sekmet-erp|Attendances / Administrator`
- `sekmet-erp|Billing Cashier`
- `sekmet-erp|Credit Control / Manager`
- `sekmet-erp|Employees / Administrator`
- `sekmet-erp|Expenses / Administrator`
- `sekmet-erp|Finance Officer`
- `sekmet-erp|Financial Risk / Manager`
- `sekmet-erp|General Manager Approver`
- `sekmet-erp|Inventory Manager`
- `sekmet-erp|Pharmacist`
- `sekmet-erp|Procurement Officer`
- `sekmet-erp|Recruitment / Administrator`
- `sekmet-erp|Storekeeper`
- `sekmet-erp|Time Off / Administrator`
- `sekmet-laboratory|Analyst`
- `sekmet-laboratory|LabClerk`
- `sekmet-laboratory|LabManager`
- `sekmet-pacs|Clinical Image Viewer`
- `sekmet-pacs|PACS Administrator`
- `sekmet-pacs|Radiology Technician`

## OpenMRS and O3

`sekmettest` receives the same eight `Organizational:*` role containers as
`sekmet-50` plus `System Developer`. OpenMRS treats `System Developer` as its
native superuser role, so its effective privilege set is every installed
OpenMRS privilege. It is the only managed profile allowed to see
`O3 Implementer Tools`.

That superuser closure is granted in OpenMRS code, never as `role_privilege`
rows, so `System Developer` legitimately holds none.
`tools/verify-sekmet-access-profiles.sh` therefore excludes a `nativeSuperuser`
container from the enumerated expectation and asserts the claim directly
instead: the role must claim the complete locked privilege catalogue, and the
live `privilege` table must equal that catalogue. Enumerating it against the
SQL role closure would report permanent drift for every profile holding the
superuser role.

`sekmet-50` receives all eight `Organizational:*` role containers, the
Prescribing Clinician marker and native Hospital Administrator. The latter
adds the native `View Administration Functions` privilege required by the
LegacyUI administration handoff. It does not receive Privilege Level: High,
Privilege Level: Full or System Developer. Doctor receives native `Add Orders`;
Nurse receives no order
origination because OpenMRS has no native lab-versus-medication primitive.
The same identity receives native Authority Clerk and, through the active
Hospital IT Administrator collection, native Authority Administrator.

### Organizational: Doctor direct native privileges

- `Add Allergies`
- `Add Encounters`
- `Add Observations`
- `Add Orders`
- `Add Patient Programs`
- `Add Problems`
- `Add Visits`
- `Create Attachments`
- `Edit Allergies`
- `Edit Conditions`
- `Edit Diagnoses`
- `Edit Encounters`
- `Edit Observations`
- `Edit Patient Programs`
- `Edit Problems`
- `Edit Visits`
- `Form Entry`
- `Get Admission Locations`
- `Get Allergies`
- `Get Beds`
- `Get Care Settings`
- `Get ChargeItemDefinition`
- `Get Concept Map Types`
- `Get Concept Reference Terms`
- `Get Concept Sources`
- `Get Concepts`
- `Get Conditions`
- `Get Diagnoses`
- `Get Encounter Roles`
- `Get Encounter Types`
- `Get Encounters`
- `Get Forms`
- `Get InventoryItem`
- `Get Locations`
- `Get Notes`
- `Get Observations`
- `Get Order Frequencies`
- `Get Order Types`
- `Get Orders`
- `Get Patient Programs`
- `Get Patients`
- `Get People`
- `Get Problems`
- `Get Procedure Types`
- `Get Procedures`
- `Get Programs`
- `Get Provider Roles`
- `Get Providers`
- `Get Queue Entries`
- `Get Queue Rooms`
- `Get Queues`
- `Get Users`
- `Get Visit Attribute Types`
- `Get Visit Types`
- `Get Visits`
- `Manage Procedures`
- `Manage Queue Entries`
- `Patient Dashboard - View Demographics Section`
- `Patient Dashboard - View Encounters Section`
- `Patient Dashboard - View Forms Section`
- `Patient Dashboard - View Graphs Section`
- `Patient Dashboard - View Overview Section`
- `Patient Dashboard - View Patient Summary`
- `Patient Dashboard - View Regimen Section`
- `Patient Overview - View Allergies`
- `Patient Overview - View Patient Actions`
- `Patient Overview - View Problem List`
- `Patient Overview - View Programs`
- `Remove Allergies`
- `Remove Problems`
- `View Allergies`
- `View Appointment Services`
- `View Appointments`
- `View Attachments`
- `View Cohorts In Cohort Module`
- `View Encounters`
- `View ERP Suppliers`
- `View Forms`
- `View Locations`
- `View Metadata Via Mapping`
- `View Navigation Menu`
- `View Observations`
- `View Order Types`
- `View Orders`
- `View OrderTemplates`
- `View Patient Programs`
- `View Patients`
- `View People`
- `View Problems`
- `View Programs`
- `View RESTWS`

### Organizational: Nurse direct native privileges

- `Add Allergies`
- `Add Encounters`
- `Add Observations`
- `Add Patient Programs`
- `Add Problems`
- `Add Visits`
- `app:adt`
- `Assign Beds`
- `Create Attachments`
- `Edit Allergies`
- `Edit Conditions`
- `Edit Diagnoses`
- `Edit Encounters`
- `Edit Observations`
- `Edit Patient Programs`
- `Edit Problems`
- `Edit Visits`
- `Form Entry`
- `Get Admission Locations`
- `Get Allergies`
- `Get Bed Tags`
- `Get Bed Type`
- `Get Beds`
- `Get Care Settings`
- `Get Concept Map Types`
- `Get Concept Reference Terms`
- `Get Concepts`
- `Get Conditions`
- `Get Diagnoses`
- `Get Encounter Roles`
- `Get Encounter Types`
- `Get Encounters`
- `Get Forms`
- `Get Locations`
- `Get Notes`
- `Get Observations`
- `Get Order Frequencies`
- `Get Order Types`
- `Get Orders`
- `Get Patient Programs`
- `Get Patients`
- `Get People`
- `Get Problems`
- `Get Programs`
- `Get Provider Roles`
- `Get Providers`
- `Get Queue Entries`
- `Get Queue Rooms`
- `Get Queues`
- `Get Users`
- `Get Visit Attribute Types`
- `Get Visit Types`
- `Get Visits`
- `Manage Queue Entries`
- `Manage Queue Rooms`
- `Patient Dashboard - View Demographics Section`
- `Patient Dashboard - View Encounters Section`
- `Patient Dashboard - View Forms Section`
- `Patient Dashboard - View Graphs Section`
- `Patient Dashboard - View Overview Section`
- `Patient Dashboard - View Patient Summary`
- `Patient Dashboard - View Regimen Section`
- `Patient Overview - View Allergies`
- `Patient Overview - View Patient Actions`
- `Patient Overview - View Problem List`
- `Patient Overview - View Programs`
- `Remove Allergies`
- `Remove Problems`
- `View Allergies`
- `View Appointments`
- `View Attachments`
- `View Cohorts In Cohort Module`
- `View Encounters`
- `View Forms`
- `View Locations`
- `View Metadata Via Mapping`
- `View Navigation Menu`
- `View Observations`
- `View Order Types`
- `View Orders`
- `View Patient Programs`
- `View Patients`
- `View People`
- `View Problems`
- `View Programs`
- `View RESTWS`

### Organizational: Registration Clerk direct native privileges

- `Add Encounters`
- `Add Patient Identifiers`
- `Add Patients`
- `Add People`
- `Add Visits`
- `app:appointments:manageServiceAvailability`
- `app:appointments:manageServices`
- `Collect Outpatient Cash`
- `Edit Encounters`
- `Edit Patient Identifiers`
- `Edit Patients`
- `Edit People`
- `Edit Visits`
- `Get Care Settings`
- `Get Concepts`
- `Get Encounter Roles`
- `Get Encounter Types`
- `Get Encounters`
- `Get Identifier Types`
- `Get Locations`
- `Get Patient Identifiers`
- `Get Patients`
- `Get People`
- `Get Person Attribute Types`
- `Get Providers`
- `Get Queue Entries`
- `Get Queue Rooms`
- `Get Queues`
- `Get Users`
- `Get Visit Attribute Types`
- `Get Visit Types`
- `Get Visits`
- `Manage Appointment Services`
- `Manage Appointments`
- `Manage Queue Entries`
- `Manage Queue Rooms`
- `View Appointment Services`
- `View Appointments`
- `View Encounter Types`
- `View Encounters`
- `View Identifier Types`
- `View Locations`
- `View Navigation Menu`
- `View Patient Financial Status`
- `View Patient Identifiers`
- `View Patients`
- `View People`
- `View Person Attribute Types`
- `View RESTWS`

### Organizational: Pharmacist direct native privileges

- `Add Encounters`
- `Edit Medication Dispense`
- `Get Allergies`
- `Get ChargeItemDefinition`
- `Get Concept Sources`
- `Get Concepts`
- `Get Diagnoses`
- `Get Encounters`
- `Get InventoryItem`
- `Get Locations`
- `Get Medication Dispense`
- `Get Observations`
- `Get Orders`
- `Get Patients`
- `Get People`
- `Get Providers`
- `Get Queue Entries`
- `Get Queues`
- `Get Users`
- `Get Visits`
- `Manage Queue Entries`
- `Task: dispensing.create.dispense`
- `Task: dispensing.create.dispense.allowSubstitutions`
- `Task: dispensing.edit.dispense`

### Organizational: Ward Admitting Clerk direct native privileges

- `Add Encounters`
- `app:adt`
- `Assign Beds`
- `Get Admission Locations`
- `Get Bed Tags`
- `Get Bed Type`
- `Get Beds`
- `Get Concept Map Types`
- `Get Concept Reference Terms`
- `Get Concepts`
- `Get Encounters`
- `Get Locations`
- `Get Observations`
- `Get Orders`
- `Get Patients`
- `Get People`
- `Get Users`
- `Get Visits`
- `View Attachments`
- `View Metadata Via Mapping`
- `View Navigation Menu`
- `View RESTWS`

### Organizational: Radiologist direct native privileges

- `Add Observations`
- `Edit Observations`
- `Get Concepts`
- `Get Encounters`
- `Get Locations`
- `Get Observations`
- `Get Order Types`
- `Get Orders`
- `Get Patients`
- `Get People`
- `Get Procedure Types`
- `Get Procedures`
- `Get Providers`
- `Get Users`
- `Get Visits`
- `Manage Procedures`
- `View Attachments`
- `View Navigation Menu`
- `View RESTWS`

### Organizational: Radiology Scheduler direct native privileges

- `Get Concepts`
- `Get Locations`
- `Get Patients`
- `Get People`
- `Get Providers`
- `Get Users`
- `Get Visits`
- `Manage Appointments`
- `View Appointment Services`
- `View Appointments`
- `View Navigation Menu`
- `View RESTWS`

### Organizational: Billing Cashier direct native privileges

- `Collect Outpatient Cash`
- `Get Concepts`
- `Get Encounters`
- `Get Identifier Types`
- `Get Locations`
- `Get Patient Identifiers`
- `Get Patients`
- `Get People`
- `Get Providers`
- `Get Queue Entries`
- `Get Queue Rooms`
- `Get Queues`
- `Get Users`
- `Get Visits`
- `Manage Queue Entries`
- `View Navigation Menu`
- `View Patient Financial Status`
- `View RESTWS`


## Odoo

Keycloak role strings are resolved exactly against Odoo's native English
`res.groups.full_name`; the adapter replaces `groups_id` on login. Odoo does
not assign a flat privilege list: direct groups imply further groups, and the
installed registry derives model read/write/create/unlink ACLs plus record
rules. The read-only runtime verifier records the complete direct/effective
group, ACL and rule result for each deployed account.

### golden-test direct Odoo groups

- `Administration / Settings`
- `Attendances / Administrator`
- `Billing Cashier`
- `Credit Control / Manager`
- `Employees / Administrator`
- `Expenses / Administrator`
- `Finance Officer`
- `Financial Risk / Manager`
- `General Manager Approver`
- `Inventory / Administrator`
- `Inventory Manager`
- `Invoicing / Billing`
- `Pharmacist`
- `Procurement Officer`
- `Purchase / Administrator`
- `Recruitment / Administrator`
- `Sales / Administrator`
- `Storekeeper`
- `Time Off / Administrator`

### hospital-admin direct Odoo groups

- `Attendances / Administrator`
- `Billing Cashier`
- `Credit Control / Manager`
- `Employees / Administrator`
- `Expenses / Administrator`
- `Finance Officer`
- `Financial Risk / Manager`
- `General Manager Approver`
- `Inventory Manager`
- `Pharmacist`
- `Procurement Officer`
- `Recruitment / Administrator`
- `Storekeeper`
- `Time Off / Administrator`

The `hospital-admin` (`sekmet-50`) identity deliberately receives no direct `Administration /
Settings` or `Technical / ...` group. Odoo's native recursive implied-group
graph legitimately expands its direct business-administrator groups into
feature groups including `Extra Rights / Technical Features` and several
`Technical / ...` groups. Those implications are not direct assignments and
do not grant Settings or Access Rights. The runtime verifier compares the
exact recursive group closure, model ACL projection and applicable record
rules. Unknown claimed direct groups remain failures and must be corrected at
the canonical role name, never aliased.

The installed native `base_install_request` addon deliberately exposes the
read-only Apps catalogue and `Request Access` to ordinary internal users. That
surface is not module administration: `sekmet-50` cannot see Settings or the
module `Activate`, `Upgrade` and `Uninstall` actions, and cannot review install
requests. Do not hide the native request workflow or mistake Apps visibility
for a system-administrator grant.

## SENAITE

The OIDC boundary accepts exactly `Manager`, `LabManager`, `Analyst` and
`LabClerk` and replaces the stored PAS roles on login. `sekmettest` receives
Manager; `sekmet-50` receives the ordinary LabManager, Analyst and LabClerk
collection union. The native catalogue records
21 roles, 342 permissions and
21 workflow consumers. The SEKMET native
startup reconciliation removes `Manage users` and `FTP access`
from `LabManager` while leaving them on `Manager`.

## Superset

The OIDC boundary accepts `Admin`, `Hospital Administrator`, `Gamma`,
`Hospital Analytics Viewer` and `Hospital Analytics Author`.
`sekmettest` retains Admin for implementation diagnostics. The protected
`sekmet-50` profile receives the union of ordinary Viewer and Author roles.

The current source declares the Viewer permission pairs below and the
additional Author pairs separately. Native role and datasource readback
remains required on the exact release.

### Hospital Analytics Viewer source permission pairs

- `can_csv|Superset`
- `can_dashboard_permalink|Superset`
- `can_dashboard|Superset`
- `can_explore_json|Superset`
- `can_export|Chart`
- `can_export|Dashboard`
- `can_fetch_datasource_metadata|Superset`
- `can_get_column_values|Datasource`
- `can_get_value|KV`
- `can_get|Datasource`
- `can_log|Superset`
- `can_query_form_data|Api`
- `can_query|Api`
- `can_read|AdvancedDataType`
- `can_read|AvailableDomains`
- `can_read|Chart`
- `can_read|Dashboard`
- `can_read|DashboardFilterStateRestApi`
- `can_read|DashboardPermalinkRestApi`
- `can_read|Dataset`
- `can_read|Explore`
- `can_read|ExploreFormDataRestApi`
- `can_read|ExplorePermalinkRestApi`
- `can_read|Tag`
- `can_recent_activity|Log`
- `can_samples|Datasource`
- `can_slice|Superset`
- `can_tags|TagView`
- `can_time_range|Api`
- `can_view_chart_as_table|Dashboard`
- `can_view_query|Dashboard`
- `menu_access|Charts`
- `menu_access|Dashboards`
- `menu_access|Data`
- `menu_access|Datasets`
- `menu_access|Home`

### Additional Hospital Analytics Author source permission pairs

- `can_explore|Superset`
- `can_share_chart|Superset`
- `can_share_dashboard|Superset`
- `can_store|KV`
- `can_write|Chart`
- `can_write|Dashboard`
- `can_write|DashboardFilterStateRestApi`
- `can_write|DashboardPermalinkRestApi`
- `can_write|ExploreFormDataRestApi`
- `can_write|ExplorePermalinkRestApi`

## Orthanc

Orthanc authorization remains owned by the internal authorization service and
its mounted native policy. `sekmettest` receives `Admin` (permission `all`)
plus the ordinary PACS staff roles; `sekmet-50` receives the union of
ordinary PACS staff roles (`Clinical Image Viewer`, `PACS Administrator`,
and `Radiology Technician`). The mounted policy also defines the composite
`Hospital Administrator` PACS role with:

- `anonymize`
- `delete`
- `download`
- `modify`
- `q-r-remote-modalities`
- `send`
- `share`
- `upload`
- `view`
- `worklists`

The assignable `Radiology Technician` collection receives:

- `download`
- `upload`
- `view`
- `worklists`

The ordering Doctor, Radiologist and Radiology Manager receive the
restricted `Clinical Image Viewer` role:

- `download`
- `view`

The separately assignable `PACS Administrator` receives:

- `admin-permissions`
- `settings`
- `view`
- `worklists`

The authorization service stays internal. The runtime verifier compares its
mounted policy byte-for-meaning against this source declaration and checks the
two protected users' exact `sekmet-pacs` Keycloak roles.

## Runtime verification

Run from the repository root on the deployment host after both users have
completed a fresh login to each enabled application:

```bash
ENABLE_ORTHANC=true bash tools/verify-sekmet-access-profiles.sh --scope live
```

The verifier is read-only. It emits role and permission names only, never
credentials, tokens, PHI or application data. A source ledger cannot replace
this deployed native-projection readback against the canonical live deployment.
