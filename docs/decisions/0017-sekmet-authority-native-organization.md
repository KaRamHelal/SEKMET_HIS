# Decision 0017: SEKMET Authority is a native organizational access layer

Status: accepted.

## Decision

SEKMET Authority is a thin organizational access layer between hospital IT
administrators and the existing identity and application owners. Keycloak
remains the sole owner of logins, passwords, sessions, users, groups, and client
roles. OpenBao remains the sole deployment-secret owner. OpenMRS, Odoo, SENAITE,
Orthanc, and Superset retain their native authorization models and enforcement.

SEKMET Authority owns only a checksum-bound inventory (`contracts/sekmet-iam/`),
supplied hospital job-role collections, local unions of approved collections,
operator onboarding workflows, and propagation readback. It has no database,
policy engine, EIP route, queue, cache, parallel password store, or browser
authorization logic. Ordinary access changes converge at next login.

The portal (`platform/sekmet-authority-portal`) is a source-built,
server-rendered HTML service that also renders the role-filtered application
launcher. It delegates authentication and credential handling to Keycloak,
receives its confidential client secret exclusively from OpenBao, and exposes no
raw role picker, public JSON API, or protected technical profile. The frontend
is replaceable and holds no independent authorization authority.

## Native OpenMRS role validation

Custom OpenMRS order-authorization privileges (`SEKMET: Place ...`),
`OrderService` AOP advice, and startup role mutations are prohibited. No
application's native authorization semantics are altered to fit a hospital
collection; OpenMRS enforces its installed native privileges directly.

`platform/openmrs-module-sekmet-authority` is a read-only startup validator for
four core ordinary roles loaded by the late-ordered Initializer CSV
(`ozone/ozone/distro/configs/openmrs/initializer_config/roles/roles.csv`). It
declares OpenMRS package dependencies on Initializer and EMR API, verifies exact
direct and effective role closures, fails module startup if any prohibited
custom order privilege reappears or if an ordinary role inherits protected
authority, and emits a digest-bound pass marker. It performs no request-path
interception. Where installed OpenMRS lacks native granularity (such as
separating laboratory from medication order entry), the collection omits the
broader privilege rather than inventing a custom primitive or inheriting a
protected role.

## Keycloak organization and reconciliation

Cold realm import receives the OpenBao-owned client UUID and secret through the
environment-substitution step; retained deployments converge the canonical
client through the identity reconciler before the organization reconciler
applies group hierarchies and fine-grained admin permissions.

Keycloak fine-grained admin permissions—not broad `realm-management` roles—scope
the portal service account. It may manage ordinary hospital users, temporary
passwords, memberships under approved collection trees, local access-model
definitions, and approved role mappings. Protected-profile members
(`sekmet-50`, `sekmettest`) and service accounts are explicitly denied. Supplied
collection groups compile from the manifest; a hospital-defined local model is
stored as a named list of supplied collection IDs on the reconciler-owned
`local-access-models` group, and assignment places the user directly in each
underlying supplied collection so no derived policy object requires separate
reconciliation.

## Current contract scope

The checksum-bound IAM contract (`contracts/sekmet-iam/`) currently defines:

- **40 supplied hospital job-role collections** organized across **24 hospital
  departments** (`contracts/sekmet-iam/access-models.json`), mapped to exact
  same-name native client-role projections across OpenMRS, Odoo, SENAITE,
  Orthanc, Superset, and SEKMET Authority;
- **19 propagation touchpoints** (`TP01`–`TP19` in
  `contracts/sekmet-iam/touchpoints.json`) covering every identity, launcher,
  SSO, native role mapping, and negative-security boundary;
- **2 protected managed profiles** (`golden-test` / `sekmettest` and
  `hospital-admin` / `sekmet-50`) excluded from ordinary portal mutation; and
- one strict **module-specialty contract**
  (`contracts/sekmet-iam/module-specialties.json`) covering every assembled
  OpenMRS OMOD, O3 MFE, SENAITE distribution, Orthanc component, and enabled
  Odoo addon.

Each assembled module is explicitly classified as specialty-bearing or
native-delegated; every native access model on an active surface is attributed
once to its owning module. Any undeclared module or unclassified, duplicate, or
cross-application model fails `tools/sekmet-iam.py validate`. O3 remains
presentation-only and cannot become an authorization owner.

## Rationale

Hospital IT staff need predictable job-role onboarding without introducing a
second IAM engine. A checksum-bound manifest makes every native role explicit;
fail-closed reconciliation prevents silent privilege drift; Keycloak groups
coordinate login-to-application mapping; and native application enforcement
eliminates duplicate policy logic.

## Consequences

- New native application roles are inventoried explicitly and never become
  assignable merely by runtime discovery.
- New assembled modules must declare their IAM classification before merge, even
  when they introduce no independent access model.
- Access-boundary changes update the corresponding `TP01`–`TP19` touchpoints and
  negative tests in the same change.
- No cross-application EIP route is added for IAM because access metadata is not
  clinical or financial domain data.
