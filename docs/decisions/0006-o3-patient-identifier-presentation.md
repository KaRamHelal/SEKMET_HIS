# O3 patient identifier presentation

## Decision

The canonical OpenMRS patient identifier type remains identified by UUID
`05a29f94-c0ed-11e2-94be-8c13b969e334` and keeps its OpenMRS-owned internal
name and contracts. O3 presents that one type as `SEKMET Patient ID` in English
and `معرّف مريض سيكمت` in Arabic.

The mapping is a presentation-boundary adapter in the shared O3 framework and
is applied by every known O3 renderer: patient banners, registration, queue
service, Form Builder and Implementer Tools. It is keyed by UUID, never by the
mutable upstream display text.

## Boundary

No identifier value, REST/FHIR payload, database value, registration field key,
configuration key or backend metadata is renamed. Other identifier types retain
their upstream labels. Extending this mapping beyond O3 or to another UUID
requires a new explicit decision.

## Authority

Maintainer architectural decision recorded on 2026-08-26 for bilingual O3 presentation.
