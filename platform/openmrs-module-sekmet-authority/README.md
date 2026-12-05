# SEKMET Authority OpenMRS module

This source-built OMOD is a read-only startup validator for the native OpenMRS
role catalogue. It grants nothing, mutates nothing, advises no service and has
no request-path behavior. Initializer owns role persistence; OpenMRS owns
privileges and authorization; Keycloak projects exact native role names.

## Supported contract

Version `1.0.0.0.10-SNAPSHOT` targets repository-pinned OpenMRS Platform 2.8.8,
Initializer 2.12.0 and EMR API 3.4.0. The dependency declarations use OpenMRS
package names (`org.openmrs.module.initializer` and
`org.openmrs.module.emrapi`), not Maven artifact IDs. OpenMRS therefore starts
the validator only after both dependency activators have completed.

The sole authoritative role definition is the late-ordered Initializer file
`ozone/ozone/distro/configs/openmrs/initializer_config/roles/roles.csv`, which
defines 12 native OpenMRS roles. Maven packages those exact bytes into the API
JAR. At startup the OMOD verifies the packaged digest and the exact UUID,
direct-parent, and direct-privilege sets for the 4 core ordinary roles:

- `Organizational: Doctor`
- `Organizational: Nurse`
- `Organizational: Registration Clerk`
- `Organizational: Pharmacist`

Doctor receives native `Add Orders`. Nurse receives no order-origination
privilege because installed OpenMRS has no native primitive that separates
laboratory from medication order entry. No broader grant substitutes for that
missing granularity.

## Runtime behavior

`SekmetAuthorityActivator.started()` reads the packaged CSV and the OpenMRS
`UserService`. It fails module activation when a required role is missing,
when UUID/direct closure differs, when an ordinary role effectively inherits
`Privilege Level: High`, `Privilege Level: Full` or `System Developer`, when
Doctor lacks `Add Orders`, when Nurse gains it, or when any of the six removed
`SEKMET: Place ...` privileges exists.

Success emits exactly one metadata-only marker:

```text
SEKMET_AUTHORITY_CATALOGUE=PASS digest=<sha256> roles=4 behavior=read-only
```

There is no advice, HTTP endpoint, EIP route, database, migration, scheduler,
secret, user mutation or privilege mutation.

## Build install upgrade and rollback

The repository reactor builds
`omod/target/sekmet-authority-1.0.0.0.10-SNAPSHOT.omod`; the Ozone distro copies the
same reactor artifact into its modules directory. Builds and deployments run on
the deployment host through `deploy/srx-compose.sh` and an exact release manifest.

Upgrade the CSV and validator in the same release. The OMOD is safe to remove
because it owns no persistent metadata; the Initializer CSV remains the role
owner. Rollback activates the prior exact release and restores its bundled CSV
and validator together. Never edit roles in the database to make the validator
start.

## Verification and diagnostics

- `RoleCatalogueValidatorTest` proves exact closure acceptance and rejection of
  invented privileges, protected inheritance and Nurse order origination.
- `tools/check-sekmet-order-authority.py` binds dependency syntax, late loading,
  absence of advice/privilege declarations, source catalogue, reactor/distro
  assembly and documentation.
- `tools/verify-openmrs-omod-outputs.sh` proves the packaged OMOD matches the
  reactor output.
- Runtime acceptance requires the module to be started, the digest marker to
  match the release CSV, the six custom privileges to be absent, and the four
  exact native closures to match database readback.

A `ModuleFactory` dependency or startup error is a failed deployment. Fix the
package/version or role-loading defect; do not weaken the validator.

## Security and ownership

OpenMRS remains the authorization system of record. This module does not
enforce orders or replace native privilege checks. It deliberately prevents
the earlier unauthorized custom authorization semantics from returning.
Operational handling follows
`docs/architecture/srx-openmrs-module-standard.md` and
`docs/operations/sekmet-authority.md`.

## SRX downstream revision 1.0.0.0.10-SNAPSHOT

Package the Registration Clerk's native `Manage Appointment Services`,
`app:appointments:manageServices`, and `app:appointments:manageServiceAvailability`
privileges so clerks can configure clinic services and schedules.
