# SRX downstream changes

## 2026-09-14 — Preserve persisted order attribute references

- Copy an already-persisted order attribute through its native raw value
  reference so copy and revision do not require legacy datatype metadata.
- Retain the native typed-value path for a not-yet-persisted attribute and keep
  attribute identity, ownership, void history and revision filtering unchanged.

## 2026-09-09 — Order revisions preserve active attributes

- Copy order attributes into independent child records instead of dropping or
  sharing their persistence identity and owner.
- Preserve the complete attribute history for a general order copy, while a
  clinical revision carries only the active signed attribute values into the
  new order for native validation and persistence.

## 2026-09-04 — Disabled optional modules do not poison startup ordering

- Build the OpenMRS module startup graph only from modules that are actual
  startup candidates.
- Preserve required and aware-of ordering when both modules are candidates.
- Ignore ordering edges from loaded modules deliberately excluded from startup;
  required-module enforcement remains owned by the existing start-time check.

This corrects the retained RC3 predecessor case in which Billing and Stock
Management remain assembled for negative proof but have their `*.started`
properties set to `false`. Initializer remains aware of Billing for upstream
compatibility without being deadlocked by the disabled module.
