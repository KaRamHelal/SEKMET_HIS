# Decision 0017: SEKMET Authority is a native organizational access layer

Date: 2026-08-30; corrected 2026-08-31
Authority: Project maintainers (HIS-0014, including the native-granularity correction)

## Decision

Implement one thin SEKMET Authority module between hospital operators and the
existing identity/application owners. Keycloak remains the sole owner of
logins, passwords, sessions, users, groups and client roles. OpenBao remains the
sole deployment-secret owner. OpenMRS, Odoo, SENAITE and Superset retain their
native authorization models and enforcement.

Authority owns only a checksum-bound inventory, supplied hospital collections,
local unions of approved collections, operator workflows and propagation
readback. It has no database, policy engine, EIP, queue, cache, parallel
password store or browser authorization logic. Ordinary access changes may
converge at next login.

The portal is required but deliberately thin and server-rendered. It delegates
authentication and credential behavior to Keycloak and exposes no raw role
picker or protected profile. The frontend is replaceable and has no authority.

The earlier custom OpenMRS order-authorization design is superseded. Its six
`SEKMET: Place ...` privileges, `OrderService` advice and startup role mutation
are prohibited and removed. No application behavior changes to fit a hospital
collection. OpenMRS continues to enforce its installed native privileges.

The replacement OMOD is a read-only startup validator for four exact ordinary
roles loaded by the canonical late Initializer CSV. It declares OpenMRS package
dependencies on Initializer and EMR API, validates exact direct and effective
closures, fails if the removed custom privileges reappear, and emits a
digest-bound marker. It has no request-path behavior. Where installed OpenMRS
lacks native granularity—currently distinct laboratory versus medication order
origination—the collection omits that capability. It never invents a primitive
or inherits a protected broad role.

Protected authorization `HIS-0014-PCA-002` separately binds the Keycloak
organization and thin-portal task. The portal is one source-built,
server-rendered service and may also render the role-filtered launcher. It has
no database, cache, queue, public JSON API or browser-side authorization. Its
confidential client secret is generated and materialized only by OpenBao.

Protected authorization `HIS-0014-PCA-006` closes the retained-realm client
propagation gap exposed by the first activated release. Cold import receives
the existing OpenBao-owned UUID and secret through the existing
env-substitution service. Retained deployments create or converge that same
canonical client through the existing identity reconciler before the separate
organization reconciler applies groups and fine-grained permissions. No second
client, secret owner, portal setter or manual Keycloak exception is permitted.

Keycloak fine-grained admin permissions, not broad `realm-management` roles,
limit the portal service account. It may manage ordinary users, temporary
passwords, memberships below the supplied/local collection trees, local model
groups and only the approved role mappings. Protected-profile members and
service accounts are explicitly denied. Supplied groups compile from the
manifest; a hospital-defined model is a named list of selected supplied
collections, stored as one attribute on the reconciler-owned
`local-access-models` group rather than as a Keycloak group of its own.
Assignment places the person in each source collection, so the union is the one
those collections already declare and no derived object needs reconciling. The
portal keeps no second policy record.

The first twelve collections are Doctor, Nurse, Pharmacist, Lab Manager, Lab
Technician, Lab Reception Clerk, Registration Clerk, Finance Officer, Billing
Cashier, Analytics Viewer, Hospital IT Clerk and Hospital IT Administrator.
Storekeeper, Inventory Manager, Procurement Officer, Clinical Administrator and
Radiology Technician were admitted later, bringing the current total to
seventeen. All seventeen are active and portal-assignable through exact
same-name native client-role projections. Default-off applications remain excluded.

The checksum root also contains one strict module-specialty contract. It
exact-covers the canonical OpenMRS OMOD, O3 MFE, SENAITE distribution and
enabled Odoo-addon assemblies. Each module is explicitly specialty-bearing or
native-delegated; every native model on a complete surface is attributed once
to an assembled specialty module. Any future undeclared module or unclassified,
duplicate or cross-application model fails the existing static IAM guard. O3
remains presentation-only and cannot become an authorization owner.

## Rationale

The hospital needs omissions to become visible without creating another IAM
system. A strong manifest makes every expected native role explicit; fail-closed
adapters prevent silent omission; Keycloak groups solve login-to-application
organization; and native enforcement avoids duplicating application policy.
This is the smallest maintainable design that still survives replacement of
the portal frontend or an application module.

## Consequences

- New native roles are cheap to inventory but cannot become assignable by
  discovery alone.
- New assembled modules cannot land before their IAM effect is explicitly
  classified, even when the correct classification is no independent model.
- Default-off applications remain inventory-only until separately activated.
- Each repair updates its complete TP01-TP18 propagation path and negative
  tests.
- There is no new application-pair EIP because IAM changes are not domain data.
- Authority builds/deployments wait behind Arabic builds/deployments and any
  authorizer-owned Arabic failure recovery.
