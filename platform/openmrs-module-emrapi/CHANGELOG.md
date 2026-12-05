# Changelog

## SRX unreleased

- Derive the native Procedure UUID from an exact Imaging Order before service
  validation and require its existing Imaging type, ordered concept, patient,
  encounter, performer, completed status and actual start/end facts.
- Add nullable requested-order and performer lineage to the native EMRAPI Procedure record, including retained-state migration, validation and REST representation.
- Add a bundled FHIR2 4.2.0 extension that reads and searches those same native records as FHIR R4 Procedure without introducing another Procedure store or write API.
