# Changelog

## SRX D106 — 2026-09-13

- Allow the existing attachment upload resource to link an order only when it
  is a TestOrder, ReferralOrder or has the exact canonical Imaging OrderType
  UUID `80a9242f-bf45-4f7d-9654-8b7fd7412532`.
- Preserve the existing patient, visit, encounter, void and order readback
  validation.
- Add no OrderExpansion dependency, persistent model or field, REST route,
  migration or compatibility alias.

## SRX D94 — 2026-09-12

- Add optional native order linkage for TestOrder and ReferralOrder uploads and
  expose that nullable relation through the existing attachment
  representation.

Earlier upstream release history remains in [README.md](README.md).
