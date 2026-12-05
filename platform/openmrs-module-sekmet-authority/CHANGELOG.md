# Changelog

## 1.0.0.0.10-SNAPSHOT — 2026-09-29

- Package the Registration Clerk's native `Manage Appointment Services`,
  `app:appointments:manageServices` and
  `app:appointments:manageServiceAvailability` (HIS-0027 D3).

## 1.0.0.0.9-SNAPSHOT — 2026-09-27

- Package the Pharmacist's native `Get Diagnoses` read; without it the
  Dispensing conditions and diagnoses panel fails in FHIR2.

## 1.0.0.0.8-SNAPSHOT — 2026-09-27

- Package the Pharmacist's native `Get Concept Sources` read; without it the
  Dispensing prescription search fails in FHIR2 concept translation.

## 1.0.0.0.7-SNAPSHOT — 2026-09-27

- Package the Doctor's native `View OrderTemplates` read and the Pharmacist's
  Dispensing price and stock reads under HIS-0025-D-35.

## 1.0.0.0.6-SNAPSHOT — 2026-09-27

- Package the Doctor role's order-basket price and stock reads
  (`Get ChargeItemDefinition`, `Get InventoryItem`) under HIS-0025-D-34.

## 1.0.0.0.5-SNAPSHOT — 2026-09-26

- Package the updated native Doctor, Nurse and Ward Clerk role catalogue.

## 1.0.0.0.4-SNAPSHOT

- Package the native Ward admission/request read closure for Doctor, Nurse
  and Ward Admitting Clerk without granting Doctor bed movement.

## 1.0.0.0.3-SNAPSHOT

- Package the Doctor role's Ward and FHIR concept-source read privileges in
  the validated native catalogue for the outpatient/inpatient O3 repair.

## 1.0.0.0.2-SNAPSHOT

- The bundled native role catalogue grants Hospital Administrator Manage Metadata Mapping, View Patient Flags and Manage Patient Flags (HIS-0034 D4), so the module takes its next downstream revision.

## 1.0.0.0.1-SNAPSHOT

- The bundled native role catalogue gains Organizational: Billing Cashier (HIS-0020 D218). The catalogue is a production input, so the module takes its first downstream revision.

## 1.0.0-SNAPSHOT

- Remove six invented order privileges, OrderService advice and startup role mutation.
- Require Initializer and EMR API by compatible OpenMRS package name.
- Validate four exact late-Initializer native role closures after dependency startup.
- Fail activation on broad inheritance, closure drift or reappearance of custom privileges.
- Emit a digest-bound read-only startup marker.
