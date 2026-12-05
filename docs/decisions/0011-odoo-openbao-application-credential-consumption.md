# Odoo consumes its OpenBao application credential through the native initializer

Date: 2026-08-28  
Status: accepted  
Authority: Project maintainers, recorded in HIS-0011 D22

## Decision

`ODOO_PASSWORD` is the one canonical Odoo application-user credential. Compose
passes `ODOO_USER` and `ODOO_PASSWORD` from the materialized OpenBao document
to the Odoo container. The existing source-built `odoo_initializer` applies
both values through Odoo ORM to the canonical `base.user_admin` record during
startup. It never logs the password.

This is install/startup configuration owned by Odoo. It is not a seed action,
database helper, migration, schema change, compatibility alias, fallback
credential or standalone post-deployment setter. When both variables are
absent the generic initializer remains usable outside this deployment; a
partial pair fails startup. The live deployment wrapper already fails closed
when the authoritative materialization is absent.

`ODOO_MASTER_PASSWORD` remains distinct: it protects database-management
operations through `admin_passwd`. `ODOO_DB_PASSWORD` remains the PostgreSQL
role credential. Consumers such as the Odoo EIP, FHIR facade and OpenMRS ERP
reader authenticate with `ODOO_USER` and `ODOO_PASSWORD` only.

Analytics is outside this application-login path. Kafka Connect reads the Odoo
database with the PostgreSQL connector credential, and analytics jobs use
`ODOO_DB_USER` and `ODOO_DB_PASSWORD`.

## Reproduced evidence

The official V2 run completed OpenMRS at 25 patients, 138 visits, 749
encounters and 2,946 observations, but Odoo remained at 0/25. The EIP had
captured the events and repeatedly received Boolean `false` from Odoo
authentication; its client then failed while casting that value to an integer
UID.

With a same-window Odoo database backup, the exact OpenBao credential was
applied once through Odoo ORM to `base.user_admin`. Authentication changed from
Boolean `false` to integer UID 2. Without restarting the EIP, Odoo projections
advanced from 0 to 25, the existing event queue drained from 616 to 0 and retry
rows remained zero. Both analytics connectors stayed running and Analytics
contained all 25 patients.

## Consequences

- A present OpenBao key is not consumption evidence; native-owner acceptance
  is mandatory.
- Odoo startup converges the canonical application identity before dependent
  EIP traffic is accepted.
- No live ORM command is part of normal operation after this correction is
  deployed; the one-time command was bounded reproduction evidence.
- The EIP client's Boolean-to-integer cast obscures authentication failure but
  is not changed by this decision; correct native credential consumption
  removes the reproduced blocker without altering EIP behavior.
